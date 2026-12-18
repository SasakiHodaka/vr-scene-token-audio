"""Loopback HTTP comparison using a single ordered workload and JSON codec."""

import argparse
from bisect import bisect_right
import gzip
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from time import perf_counter_ns
from urllib.request import Request, urlopen

from compare_dynamic_scene_queries import COMMON, IndexedObservations, verified_answer
from run_unity_representation_comparison import purpose_fields
from scene_token_composition_view import project
from scene_token_projection_increment import apply_increment, fingerprint, projection_response
from unity_observation_pipeline import Receiver, deliver, encode, load_json, produce, read_observations


MODES = ("sqlite", "raw", "full", "replacement", "increment")


class SimulatedOutage(Exception):
    """No server request is allowed during a disconnected workload step."""


def evaluate(records, config, workload, compression=False, *, local_index=False):
    def wire(value):
        data = encode(value)
        return gzip.compress(data, compresslevel=6, mtime=0) if compression else data

    def parse(data):
        return load_json(gzip.decompress(data) if compression else data)

    # The immutable source and query projection are identical for both Token variants.
    started = perf_counter_ns()
    packet = produce(records, config)
    token_build_ns = perf_counter_ns() - started
    started = perf_counter_ns()
    index = IndexedObservations(records, config, check_same_thread=False)
    index_build_ns = perf_counter_ns() - started
    timestamps = [record["observed_at_s"] for record in records]
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            started = perf_counter_ns()
            try:
                body = parse(self.rfile.read(int(self.headers["Content-Length"])))
                at, mode = body["at"], body["mode"]
                if mode == "sqlite":
                    value = index.query(body["query"], at)
                elif mode in ("raw", "full"):
                    first = body["first"]
                    frames = packet["tokens"][first:at + 1]
                    if mode == "raw":
                        value = {"records": records[bisect_right(timestamps, first - 1):bisect_right(timestamps, at)]}
                        if first == 0:
                            value["config"] = config
                    else:
                        value = {"frames": frames}
                        if first == 0:
                            value.update(metadata=packet["metadata"], schema=packet["schema"])
                else:
                    delivery = deliver(packet, "F", at)
                    if mode == "increment":
                        value = projection_response(delivery, body)
                        if value is None:
                            raise ValueError("Stale projection")
                    else:
                        value = {"projection": project(delivery, set(body["held"]) | set(body["fields"]))}
                response = wire(value)
            except (KeyError, ValueError, TypeError) as error:
                self.send_error(400, str(error))
                return
            elapsed = perf_counter_ns() - started
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(response)))
            self.send_header("X-Server-Ns", str(elapsed))
            self.end_headers()
            self.wfile.write(response)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f"http://127.0.0.1:{server.server_port}/evaluation"

        def request(mode, at, *, connected, **fields):
            if not connected:
                raise SimulatedOutage
            server_mode = "raw" if mode == "local_sqlite" else mode
            payload = wire({"mode": server_mode, "at": at, **fields})
            started = perf_counter_ns()
            with urlopen(Request(url, data=payload), timeout=10) as response:
                data = response.read()
                sender_ns = int(response.headers["X-Server-Ns"])
            elapsed = perf_counter_ns() - started
            calls.append({"mode": mode, "request_bytes": len(payload), "response_bytes": len(data),
                          "sender_ns": sender_ns, "round_trip_ns": elapsed})
            return parse(data)

        results = {}
        final = len(packet["tokens"]) - 1
        local_indexes = {}
        try:
            for mode in (*MODES, "local_sqlite") if local_index else MODES:
                started = perf_counter_ns()
                cached, horizons, buffers, answers, receiver_ns = {}, {}, {}, [], 0
                call_start = len(calls)
                for item in workload["requests"]:
                    who = item["recipient"]
                    at = final if item["at_s"] == "final" else item["at_s"]
                    query = item["query"]
                    key = (who, at)
                    connected = item.get("connected", True)
                    if type(connected) is not bool:
                        raise ValueError("connected must be Boolean")
                    start_exchanges = len(calls)
                    try:
                        if mode == "sqlite":
                            query_key = (key, encode(query))
                            if query_key not in cached:
                                cached[query_key] = request(mode, at, connected=connected, query=query)
                            actual = cached[query_key]
                        elif mode in ("raw", "full", "local_sqlite"):
                            horizon, local = horizons.get(who, (-1, None))
                            if at > horizon:
                                response = request(mode, at, connected=connected, first=horizon + 1)
                                received = buffers.setdefault(who, {"frames": [], "records": []})
                                for name, value in response.items():
                                    if name in ("frames", "records"):
                                        received[name].extend(value)
                                    else:
                                        received[name] = value
                                start_restore = perf_counter_ns()
                                if mode == "raw":
                                    local = produce(received["records"], received["config"])
                                elif mode == "local_sqlite":
                                    updated = IndexedObservations(received["records"], received["config"])
                                    if who in local_indexes:
                                        local_indexes[who].db.close()
                                    local_indexes[who] = local = updated
                                else:
                                    local = {"schema": received["schema"], "metadata": received["metadata"],
                                             "tokens": received["frames"]}
                                horizons[who] = at, local
                                receiver_ns += perf_counter_ns() - start_restore
                            begin = perf_counter_ns()
                            if mode == "local_sqlite":
                                actual = local.query(query, at)
                            else:
                                if key not in cached:
                                    cached[key] = Receiver.from_packet(deliver(local, "F", at))
                                actual = verified_answer(cached[key], query)
                            receiver_ns += perf_counter_ns() - begin
                        else:
                            fields, local = cached.get(key, (set(), None))
                            if local is None:
                                response = request(mode, at, connected=connected, held=[], fields=sorted(COMMON))
                                fields, local = set(COMMON), response["projection"]
                            needed = purpose_fields(query) - fields
                            if needed:
                                response = request(mode, at, connected=connected, held=sorted(fields), fields=sorted(needed),
                                                   base=fingerprint(local))
                                begin = perf_counter_ns()
                                local = apply_increment(local, response["increment"]) if mode == "increment" else response["projection"]
                                receiver_ns += perf_counter_ns() - begin
                                fields |= needed
                            cached[key] = fields, local
                            begin = perf_counter_ns()
                            actual = verified_answer(Receiver.from_packet(local), query)
                            receiver_ns += perf_counter_ns() - begin
                    except SimulatedOutage:
                        actual = {"status": "hold", "value": None, "reason": "network-unavailable"}
                    expected = workload["expected"][item["id"]]
                    answers.append({"id": item["id"], "actual": actual, "connected": connected,
                                    "exchanges": len(calls) - start_exchanges,
                                    "correct": all(actual[field] == expected[field] for field in ("status", "value"))})
                exchanges = calls[call_start:]
                results[mode] = {"answers": answers, "exchanges": len(exchanges),
                                 "request_bytes": sum(row["request_bytes"] for row in exchanges),
                                 "response_bytes": sum(row["response_bytes"] for row in exchanges),
                                 "sender_ns": sum(row["sender_ns"] for row in exchanges),
                                 "round_trip_ns": sum(row["round_trip_ns"] for row in exchanges),
                                 "receiver_query_merge_ns": receiver_ns,
                                 "elapsed_ns": perf_counter_ns() - started}
        finally:
            for local in local_indexes.values():
                local.db.close()
            server.shutdown()
            thread.join()
            index.db.close()
    return {"transport": "loopback HTTP", "compression": "gzip-6" if compression else "none",
            "token_build_ns": token_build_ns, "index_build_ns": index_build_ns,
            "results": results, "calls": calls}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("observations", "config", "workload", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--gzip", action="store_true")
    parser.add_argument("--local-index", action="store_true", help="Include a receiver-side SQLite index over downloaded raw observations")
    args = parser.parse_args()
    report = evaluate(read_observations(args.observations), load_json(args.config.read_bytes()),
                      load_json(args.workload.read_bytes()), compression=args.gzip, local_index=args.local_index)
    report["inputs"] = {str(path): sha256(path.read_bytes()).hexdigest()
                        for path in (args.observations, args.config, args.workload)}
    with args.output.open("xb") as stream:
        stream.write(encode(report))


if __name__ == "__main__":
    main()
