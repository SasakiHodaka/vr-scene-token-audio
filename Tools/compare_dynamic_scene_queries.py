"""Compare indexed observations and Token delivery for sequential purpose changes."""

import argparse
from hashlib import sha256
from math import ceil
from pathlib import Path
import sqlite3
from statistics import median
from time import perf_counter_ns
import tracemalloc

from run_unity_representation_comparison import purpose_fields
from scene_token_composition_view import project
from scene_token_projection_increment import extend, fingerprint
from unity_observation_pipeline import (
    TOKEN, ObservationTokenBuilder, Receiver, deliver, encode, key, load_json, produce, read_observations,
    reduce, state_roots,
)


MAPS = ("state_end", "process_states", "relations")
COMMON = {"space", "work"}
HISTORY = {"history", "count", "reattachments"}


class IndexedObservations:
    """Materialize state revisions once. Resolve history and evidence by index."""

    def __init__(self, records, config, *, check_same_thread=True):
        self.db = sqlite3.connect(":memory:", check_same_thread=check_same_thread)
        self.db.executescript("""
            CREATE TABLE event(id TEXT PRIMARY KEY, time REAL, seq INTEGER, kind TEXT,
                               object TEXT, utterance TEXT, payload BLOB) WITHOUT ROWID;
            CREATE INDEX event_kind_time ON event(kind, time, seq);
            CREATE INDEX event_object_time ON event(kind, object, time, seq);
            CREATE INDEX event_utterance_time ON event(kind, utterance, time, seq);
            CREATE TABLE revision(section TEXT, address TEXT, boundary INTEGER, payload BLOB,
                                  PRIMARY KEY(section, address, boundary)) WITHOUT ROWID;
            CREATE TABLE boundary(at INTEGER PRIMARY KEY, payload BLOB);
        """)
        builder = ObservationTokenBuilder(records[0], config)
        self.meta = builder.meta
        self.final = ceil(records[-1]["observed_at_s"])
        self.db.executemany("INSERT INTO event VALUES(?,?,?,?,?,?,?)", (
            (event["event_id"], event["observed_at_s"], event["sequence"], event["kind"],
             event.get("object_id"), event.get("utterance_id"), encode(event)) for event in records))
        cursor = 0
        before = {name: {} for name in MAPS}
        for boundary in range(self.final + 1):
            snapshot = builder.snapshot
            while cursor < len(records) and records[cursor]["observed_at_s"] <= boundary:
                reduce(snapshot, records[cursor], self.meta)
                cursor += 1
            for name in MAPS:
                previous, current = before[name], snapshot[name]
                self.db.executemany("INSERT INTO revision VALUES(?,?,?,?)", (
                    (name, address, boundary, encode(current[address]) if address in current else None)
                    for address in previous.keys() | current.keys()
                    if previous.get(address) != current.get(address)))
                before[name] = current.copy()
            self.db.execute("INSERT INTO boundary VALUES(?,?)", (boundary, encode({
                name: value for name, value in snapshot.items() if name not in (*MAPS, "evidence")
            })))
        self.db.commit()

    def latest(self, section, at, address=None):
        if address is not None:
            row = self.db.execute("""
                SELECT payload FROM revision WHERE section=? AND address=? AND boundary<=?
                ORDER BY boundary DESC LIMIT 1
            """, (section, address, at)).fetchone()
            return {address: load_json(row[0])} if row and row[0] is not None else {}
        return {address: load_json(payload) for address, payload in self.db.execute("""
            SELECT r.address, r.payload FROM revision r JOIN (
                SELECT address, MAX(boundary) AS last FROM revision
                WHERE section=? AND boundary<=? GROUP BY address
            ) AS latest ON r.address=latest.address AND r.boundary=latest.last
            WHERE r.section=? AND r.payload IS NOT NULL
        """, (section, at, section))}

    def query(self, query, at):
        boundary = self.db.execute("SELECT payload FROM boundary WHERE at=?", (at,)).fetchone()
        snapshot = dict(load_json(boundary[0]), state_end={}, process_states={}, relations={}, evidence={})
        kind = query["kind"]
        events = []
        if kind == "state":
            domain, entity, field = (query[name] for name in ("domain", "entity", "field"))
            address = key(domain, entity, "connection" if domain == "attachment" and field == "target_id" else field)
            snapshot["state_end"] = self.latest("state_end", at, address)
        elif kind == "attachment_count":
            for entity in query["objects"]:
                snapshot["state_end"].update(self.latest("state_end", at, key("attachment", entity, "connection")))
        elif kind in HISTORY:
            if query.get("object"):
                rows = self.db.execute("""SELECT payload FROM event
                    WHERE kind='operation' AND object=? AND time<=? ORDER BY time, seq""", (query["object"], at))
            else:
                rows = self.db.execute("""SELECT payload FROM event
                    WHERE kind='operation' AND time<=? ORDER BY time, seq""", (at,))
            events = [load_json(payload) for payload, in rows]
        elif kind in {"target", "speech_part", "assigned", "relevant", "speech_context"}:
            snapshot["relations"] = self.latest("relations", at)
            if kind in {"relevant", "speech_context"}:
                snapshot["process_states"] = self.latest("process_states", at)
            if kind == "speech_context":
                snapshot["state_end"] = self.latest("state_end", at)
                events = [load_json(payload) for payload, in self.db.execute("""
                    SELECT payload FROM event WHERE kind='speech' AND utterance=? AND time<=? ORDER BY time, seq
                """, (query["speech"], at))]
        else:
            raise ValueError(f"Unsupported index query: {kind}")
        roots = {eid for cell in snapshot["state_end"].values() for eid in state_roots(cell)}
        roots.update(cell["evidence_id"] for name in ("process_states", "relations")
                     for cell in snapshot[name].values())
        for eid in roots:
            row = self.db.execute("SELECT payload FROM event WHERE id=? AND time<=?", (eid, at)).fetchone()
            if row:
                snapshot["evidence"][eid] = load_json(row[0])
        frame = {"index": at, "at_s": at, "events": events, "snapshot": snapshot}
        receiver = Receiver.from_packet({
            "schema": TOKEN, "metadata": self.meta, "tokens": [frame],
            "delivery": {"at_s": at, "indices": [at]},
        })
        # The SQL range covers the complete history of the queried operation scope.
        receiver.complete = kind in HISTORY
        return receiver.query(query)


def evaluate(records, config, requests, expected, *, fetch=True, incremental=False):
    def timed(action):
        start = perf_counter_ns()
        result = action()
        return result, perf_counter_ns() - start

    index, build_index = timed(lambda: IndexedObservations(records, config))
    try:
        packet, build_token = timed(lambda: produce(records, config))
        token_bytes = len(encode(packet))
        database_bytes = index.db.execute("PRAGMA page_count").fetchone()[0] * index.db.execute(
            "PRAGMA page_size").fetchone()[0]
        full, full_horizon, adaptive, rows = {}, {}, {}, []
        for request in requests:
            who, query = request["recipient"], request["query"]
            at = index.final if request["at_s"] == "final" else request["at_s"]
            scope = (who, at)
            full_started = perf_counter_ns()
            previous_horizon = full_horizon.get(who, -1)
            if at > previous_horizon:
                full_update = {"tokens": packet["tokens"][previous_horizon + 1:at + 1]}
                if previous_horizon == -1:
                    full_update.update(schema=packet["schema"], metadata=packet["metadata"])
                full_bytes = len(encode(full_update))
                full_horizon[who] = at
            else:
                full_bytes = 0
            if scope not in full:
                full[scope] = Receiver.from_packet(deliver(packet, "F", at))
            full_preparation_ns = perf_counter_ns() - full_started
            adaptive_started = perf_counter_ns()
            initial_bytes = additional_bytes = projection_ns = 0
            fields, agent = adaptive.get(scope, (None, None))
            if fields is None:
                fields = set(COMMON)
                initial, projection_ns = timed(lambda: encode(project(deliver(packet, "F", at), fields)))
                initial_bytes = len(initial)
                agent = Receiver(initial)
                adaptive[scope] = fields, agent
            needed = purpose_fields(query)
            absent = needed - fields
            fetched = False
            if absent and fetch and request.get("fetch_available", True):
                request_body = {"at_s": at, "recipient": who, "fields": sorted(absent)}
                expanded = fields | absent
                if incremental:
                    request_body["base"] = fingerprint(agent.packet)
                    (response, merged), elapsed = timed(lambda: extend(
                        agent.packet, project(deliver(packet, "F", at), expanded)))
                    agent = Receiver.from_packet(merged)
                else:
                    response, elapsed = timed(lambda: encode(project(deliver(packet, "F", at), expanded)))
                    agent = Receiver(response)
                request_wire = encode(request_body)
                fields = expanded
                projection_ns += elapsed
                additional_bytes = len(request_wire) + len(response)
                adaptive[scope] = fields, agent
                fetched = True
            adaptive_preparation_ns = perf_counter_ns() - adaptive_started
            alternatives = (
                ("sqlite_local", lambda: index.query(query, at), 0, 0, 0),
                ("full_token", lambda: full[scope].query(query), full_bytes, 0, full_preparation_ns),
                ("adaptive_token", lambda: verified_answer(agent, query) if needed <= fields else
                 {"status": "unavailable", "value": None, "trace_complete": None},
                 initial_bytes, additional_bytes, adaptive_preparation_ns),
            )
            for mode, action, initial, additional, preparation in alternatives:
                actual, latency = timed(action)
                oracle = expected[request["id"]]
                matches = all(actual[name] == oracle[name] for name in ("status", "value"))
                outcome = ("correct" if actual["status"] == "known" else "appropriate_hold") if matches else (
                    "wrong_answer" if actual["status"] == "known" else "information_hold")
                rows.append({"id": request["id"], "recipient": who, "at_s": at, "mode": mode,
                             "outcome": outcome, "actual": actual, "query_ns": latency,
                             "preparation_ns": preparation,
                             "initial_bytes": initial, "additional_bytes": additional,
                             "additional_requests": int(mode == "adaptive_token" and fetched),
                             "projection_ns": projection_ns if mode == "adaptive_token" else 0})
        return {"build_index_ns": build_index, "build_token_ns": build_token, "token_bytes": token_bytes,
                "sqlite_pages_bytes": database_bytes, "fetch_enabled": fetch,
                "incremental": incremental, "rows": rows}
    finally:
        index.db.close()


def verified_answer(receiver, query):
    result = receiver.query(query)
    if result["status"] == "known" and not result["trace_complete"]:
        return {**result, "status": "unavailable", "value": None, "reason": "missing_evidence"}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("observations", "config", "workload", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    records = read_observations(args.observations)
    config = load_json(args.config.read_bytes())
    workload = load_json(args.workload.read_bytes())
    runs = {}
    for name, fetch, incremental in (("false", False, False), ("true", True, False),
                                     ("increment", True, True)):
        options = {"fetch": fetch, "incremental": incremental}
        samples = [evaluate(records, config, workload["requests"], workload["expected"], **options)
                   for _ in range(9)]
        tracemalloc.start()
        try:
            evaluate(records, config, workload["requests"], workload["expected"], **options)
            traced_peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        runs[name] = {
            **samples[0],
            "traced_peak_python_bytes_combined_workload": traced_peak,
            "build_index_ns": median(run["build_index_ns"] for run in samples),
            "build_token_ns": median(run["build_token_ns"] for run in samples),
            "total_query_ns": {
                mode: median(sum(row["query_ns"] for row in run["rows"] if row["mode"] == mode)
                             for run in samples)
                for mode in ("sqlite_local", "full_token", "adaptive_token")
            },
            "total_with_build_ns": {
                mode: median(run["build_index_ns" if mode == "sqlite_local" else "build_token_ns"] +
                             sum(row["query_ns"] + row["preparation_ns"]
                                 for row in run["rows"] if row["mode"] == mode) for run in samples)
                for mode in ("sqlite_local", "full_token", "adaptive_token")
            },
        }
    report = {"inputs": {str(path): sha256(path.read_bytes()).hexdigest()
                         for path in (args.observations, args.config, args.workload)},
              "repeats": 9, "runs": runs}
    with args.output.open("xb") as stream:
        stream.write(encode(report))


if __name__ == "__main__":
    main()
