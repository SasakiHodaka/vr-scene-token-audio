"""scene-token-context/1: observation-cutoff state, interval changes, evidence edges.

No evaluation answers are accepted here. AVSP input is preserved without inference
of unobserved actions, speech references, or physical completion.
"""
import bisect
import copy
import math

from offline_scene_token import encode, entity, load_json, number, validate

SCHEMA = "scene-token-context/1"
FORMATS = ("context", "indexed_log", "checkpoint_log", "full_state", "temporal_graph")


def key(domain, subject, field):
    return encode([domain, subject, field]).decode("utf-8")


def cell(event, value):
    return {"value": copy.deepcopy(value), "status": "unknown" if value is None else "known",
            "observed_at_s": event["observed_at_s"], "evidence_id": event["event_id"]}


def apply(state, event):
    for field, value in event["facts"].items():
        state[key(event["domain"], entity(event), field)] = cell(event, value)


def validate_catalog(catalog):
    if set(catalog) != {"version", "provenance", "scope", "object_process", "requires", "basis"}:
        raise ValueError("Invalid catalog fields")
    if catalog["provenance"] != "synthetic" or not all(isinstance(catalog[k], str) and catalog[k].strip() for k in ("version", "basis")):
        raise ValueError("Only explicitly labelled synthetic catalogs are supported")
    scope = catalog["scope"]
    if set(scope) != {"actors", "objects", "processes", "spatial_pairs"}:
        raise ValueError("Invalid fixed scope")
    for ids in scope.values():
        if not isinstance(ids, list) or any(not isinstance(v, str) or not v.strip() for v in ids) or len(set(ids)) != len(ids):
            raise ValueError("Invalid scope identifiers")
    if scope["spatial_pairs"] != ["pair"]:
        raise ValueError("AVSP source has exactly one fixed spatial pair")
    for obj, process in catalog["object_process"].items():
        if obj not in scope["objects"] or process not in scope["processes"]:
            raise ValueError("Catalog assignment outside scope")
    seen = set()
    for pair in catalog["requires"]:
        if not isinstance(pair, list) or len(pair) != 2 or any(p not in scope["processes"] for p in pair) or pair[0] == pair[1] or tuple(pair) in seen:
            raise ValueError("Invalid dependency")
        seen.add(tuple(pair))
    def visit(p, path):
        if p in path:
            raise ValueError("Cyclic dependencies")
        for left, right in seen:
            if left == p:
                visit(right, path | {p})
    for p in scope["processes"]:
        visit(p, set())


def materialize(document, catalog):
    """Shared source-to-facts step. Its time is charged to every representation."""
    validate(document)
    validate_catalog(catalog)
    if document["provenance"] != catalog["provenance"]:
        raise ValueError("Do not mix measured and synthetic evidence")
    state, records, utterances, operations, previous_edges = {}, [], {}, [], {}
    scope = catalog["scope"]
    for e in document["events"]:
        f, domain = e["facts"], e["domain"]
        checks = ((f.get("speaker_id"), "actors"), (f.get("actor_id"), "actors"),
                  (f.get("object_id"), "objects"), (f.get("target_id"), "objects"),
                  (f.get("process_id"), "processes"))
        if any(value is not None and value not in scope[group] for value, group in checks):
            raise ValueError("Observed identifier outside declared scope")
        before = {field: copy.deepcopy(state.get(key(domain, entity(e), field))) for field in f}
        apply(state, e)
        edges = []
        def edge(edge_id, kind, source, target, evidence, method="source_fields", value=None, time_event=None):
            result = {"id": edge_id, "kind": kind, "source": source, "target": target,
                      "status": "unknown" if target is None or (kind == "temporal" and value is None) else "resolved",
                      "value": value, "valid_at_s": (time_event or e)["occurred_at_s"], "evidence_ids": evidence,
                      "method": method, "method_version": "context-rules/1"}
            # Compare without availability metadata; unchanged assertions are not repeated.
            if previous_edges.get(edge_id) != result:
                previous_edges[edge_id] = copy.deepcopy(result)
                edges.append({**result, "known_at_sequence": e["sequence"], "observed_at_s": e["observed_at_s"]})
        if domain == "audio":
            subject = entity(e)
            edge(e["event_id"]+"/spoken_by", "spoken_by", ["utterance", subject], ["actor", f["speaker_id"]], [e["event_id"]])
            u = utterances.setdefault(subject, {})
            if f.get("event") in ("start", "end"):
                label = f["event"]
                if label in u:
                    raise ValueError("Duplicate utterance start/end; use a new utterance ID")
                u[label] = e
        elif domain == "operation":
            operations.append(e)
            source = ["event", e["event_id"]]
            edge(e["event_id"]+"/acts_on", "acts_on", source, ["object", f["object_id"]], [e["event_id"]])
            for kind, field in (("performed_by", "actor_id"), ("target_of", "target_id")):
                target = ["actor" if field == "actor_id" else "object", f[field]] if f.get(field) is not None else None
                edge(e["event_id"]+"/"+kind, kind, source, target, [e["event_id"]])
            p = catalog["object_process"].get(f["object_id"])
            edge(e["event_id"]+"/belongs_to_process", "belongs_to_process", source,
                 ["process", p] if p else None, [e["event_id"], "catalog:"+catalog["version"]], "declared_catalog")
        elif domain == "process":
            edge(e["event_id"]+"/describes_process", "describes_process", ["event", e["event_id"]],
                 ["process", f["process_id"]], [e["event_id"]])
        if domain in ("audio", "operation"):
            for operation in operations:
                for uid, u in utterances.items():
                    evidence = [operation["event_id"]] + [u[k]["event_id"] for k in ("start", "end") if k in u]
                    start, end = [u.get(k, {}).get("occurred_at_s") for k in ("start", "end")]
                    at = operation["occurred_at_s"]
                    value = None
                    if start is not None and end is not None and at is not None:
                        if end < start:
                            raise ValueError("Utterance end precedes start")
                        value = "before" if at < start else "after" if at > end else "meets_end" if at == end else "during"
                    # Retain physical time of the operation; availability is the current observation.
                    edge(operation["event_id"]+"/temporal/"+uid, "temporal", ["event", operation["event_id"]],
                         ["utterance", uid], evidence, "closed_interval_point", value, operation)
        records.append({"event": copy.deepcopy(e), "before_known": before, "relations": edges})
    metadata = {k: copy.deepcopy(v) for k, v in document.items() if k != "events"}
    return {"metadata": metadata, "catalog": copy.deepcopy(catalog), "records": records}


def boundaries(facts, width):
    if not number(width) or width == 0:
        raise ValueError("Positive finite window width required")
    end = max((r["event"]["observed_at_s"] for r in facts["records"]), default=0)
    count = math.ceil(end/width)
    if count > 10000:
        raise ValueError("Window limit exceeded")
    return [0.] + [i*width for i in range(1, count+1)]


def frames(facts, width):
    """Bootstrap at 0, then (previous boundary, boundary]. Idle windows retained."""
    result, state, i, left = [], {}, 0, None
    for k, right in enumerate(boundaries(facts, width)):
        rows, latest = [], {}
        while i < len(facts["records"]) and facts["records"][i]["event"]["observed_at_s"] <= right:
            r = facts["records"][i]
            rows.append(copy.deepcopy(r))
            apply(state, r["event"])
            for relation in r["relations"]:
                latest[relation["id"]] = relation
            i += 1
        result.append({"token_id": k, "left_s": left, "right_s": right, "state_end": copy.deepcopy(state),
                       "events": rows, "relations": list(latest.values()),
                       "coverage": {"event_ids": [r["event"]["event_id"] for r in rows],
                                    "unknown_event_times": [r["event"]["event_id"] for r in rows if r["event"]["occurred_at_s"] is None]}})
        left = right
    return result


def checkpoints(facts, width):
    """State-only views; do not build unused Token events/relations for baselines."""
    result, state, i = [], {}, 0
    for right in boundaries(facts, width):
        while i < len(facts["records"]) and facts["records"][i]["event"]["observed_at_s"] <= right:
            apply(state, facts["records"][i]["event"])
            i += 1
        result.append({"right_s": right, "state_end": copy.deepcopy(state)})
    return result


def produce(facts, representation, width=1.):
    if representation not in FORMATS:
        raise ValueError("Unknown representation")
    packet = {"schema": SCHEMA, "format": representation, "window_s": width,
              "metadata": copy.deepcopy(facts["metadata"]), "catalog": copy.deepcopy(facts["catalog"])}
    # Validate width for all variants even when no snapshots are stored.
    boundaries(facts, width)
    if representation == "context":
        packet["tokens"] = frames(facts, width)
    elif representation in ("indexed_log", "checkpoint_log", "full_state"):
        packet["records"] = copy.deepcopy(facts["records"])
        if representation != "indexed_log":
            packet["checkpoints"] = checkpoints(facts, width)
    else:
        # Event and entity nodes, versioned attribute edges, evidence relations.
        packet["event_nodes"] = [{"event": copy.deepcopy(r["event"]), "before_known": copy.deepcopy(r["before_known"])} for r in facts["records"]]
        packet["attribute_edges"] = [{"key": key(r["event"]["domain"], entity(r["event"]), field),
                                       "event_index": i, "field": field}
                                      for i, r in enumerate(facts["records"]) for field in sorted(r["event"]["facts"])]
        packet["relation_edges"] = [copy.deepcopy(edge) for r in facts["records"] for edge in r["relations"]]
        packet["entity_nodes"] = graph_nodes(facts)
    return packet


def graph_nodes(facts):
    result = [[kind, value] for group, kind in (("actors", "actor"), ("objects", "object"),
              ("processes", "process"), ("spatial_pairs", "spatial")) for value in facts["catalog"]["scope"][group]]
    result.extend(["utterance", uid] for uid in sorted({entity(r["event"]) for r in facts["records"] if r["event"]["domain"] == "audio"}))
    return result


class Receiver:
    """Native field/edge histories for L/G; interval-end reverse reads for T/S."""
    def __init__(self, wire):
        self.packet = load_json(wire)
        p = self.packet
        if p.get("schema") != SCHEMA or p.get("format") not in FORMATS:
            raise ValueError("Unknown context schema/format")
        self.format = p["format"]
        base_keys = {"schema", "format", "window_s", "metadata", "catalog"}
        extra = {"context": {"tokens"}, "indexed_log": {"records"},
                 "checkpoint_log": {"records", "checkpoints"}, "full_state": {"records", "checkpoints"},
                 "temporal_graph": {"event_nodes", "entity_nodes", "attribute_edges", "relation_edges"}}[self.format]
        if set(p) != base_keys | extra:
            raise ValueError("Unexpected/missing packet fields")
        if self.format == "context":
            self.records = [r for t in p["tokens"] for r in t["events"]]
        elif self.format == "temporal_graph":
            self.records = [{**node, "relations": []} for node in p["event_nodes"]]
            by_seq = {r["event"]["sequence"]: r for r in self.records}
            for edge in p["relation_edges"]:
                if edge["known_at_sequence"] not in by_seq:
                    raise ValueError("Graph edge without evidence event")
                by_seq[edge["known_at_sequence"]]["relations"].append(edge)
            expected_edges = [{"key": key(r["event"]["domain"], entity(r["event"]), field), "event_index": i, "field": field}
                              for i, r in enumerate(self.records) for field in sorted(r["event"]["facts"])]
            if p["attribute_edges"] != expected_edges:
                raise ValueError("Graph attribute edges differ from source facts")
        else:
            self.records = p["records"]
        self.document = {**p["metadata"], "events": [r["event"] for r in self.records]}
        validate(self.document)
        validate_catalog(p["catalog"])
        if p["metadata"]["provenance"] != p["catalog"]["provenance"]:
            raise ValueError("Mixed provenance")
        self.sequences = [r["event"]["sequence"] for r in self.records]
        self.observed = [r["event"]["observed_at_s"] for r in self.records]
        state, seen_ids = {}, set()
        for r in self.records:
            e = r["event"]
            expected = {f: state.get(key(e["domain"], entity(e), f)) for f in e["facts"]}
            if r["before_known"] != expected:
                raise ValueError("Invalid before-known values/evidence")
            apply(state, e)
            seen_ids.add(e["event_id"])
            for edge in r["relations"]:
                if edge["known_at_sequence"] != e["sequence"] or edge["observed_at_s"] != e["observed_at_s"]:
                    raise ValueError("Relation availability mismatch")
                if any(ref not in seen_ids and ref != "catalog:"+p["catalog"]["version"] for ref in edge["evidence_ids"]):
                    raise ValueError("Relation uses future/unknown evidence")
                if edge["status"] not in ("resolved", "unknown"):
                    raise ValueError("Unsupported relation status")
        canonical = {"metadata": p["metadata"], "catalog": p["catalog"], "records": self.records}
        if self.format == "temporal_graph" and p["entity_nodes"] != graph_nodes(canonical):
            raise ValueError("Graph entity nodes mismatch")
        self.ends, self.snapshots = [], []
        if self.format in ("context", "checkpoint_log", "full_state"):
            # Verify snapshots, ownership, coverage and idle boundaries, not just events.
            if self.format == "context":
                expected_frames = frames(canonical, p["window_s"])
                if p["tokens"] != expected_frames:
                    raise ValueError("Token boundary/state/coverage mismatch")
                self.snapshots = p["tokens"]
            else:
                expected = checkpoints(canonical, p["window_s"])
                if p["checkpoints"] != expected:
                    raise ValueError("Checkpoint state mismatch")
                self.snapshots = p["checkpoints"]
            self.ends = [s["right_s"] for s in self.snapshots]
        else:
            boundaries(canonical, p["window_s"])
        self.fields, self.edge_history, self.event_ids, self.adjacency = {}, {}, {}, {}
        for i, r in enumerate(self.records):
            e = r["event"]
            self.event_ids[e["event_id"]] = i
            if self.format in ("indexed_log", "checkpoint_log", "temporal_graph"):
                for f in e["facts"]:
                    self.fields.setdefault(key(e["domain"], entity(e), f), []).append(i)
            for j, edge in enumerate(r["relations"]):
                self.edge_history.setdefault(edge["id"], []).append([i, j])
                self.adjacency.setdefault(encode(edge["source"]).decode(), []).append([i, j])
        self.index = {"event_ids": self.event_ids, "field_histories": self.fields,
                      "edge_histories": self.edge_history, "adjacency": self.adjacency,
                      "sequences": self.sequences, "observed": self.observed, "snapshot_ends": self.ends}

    def canonical(self):
        return {"metadata": self.packet["metadata"], "catalog": self.packet["catalog"], "records": self.records}

    def state_cell(self, sequence, domain, subject, field):
        k = key(domain, subject, field)
        end = bisect.bisect_right(self.sequences, sequence)-1
        if end < 0:
            return None
        if self.format in ("context", "full_state"):
            at = self.observed[end]
            snapshot = self.snapshots[bisect.bisect_left(self.ends, at)]
            result = snapshot["state_end"].get(k)
            # Reverse only the requested attribute, including absence versus explicit null.
            i = bisect.bisect_right(self.observed, snapshot["right_s"])-1
            while i > end:
                r = self.records[i]
                e = r["event"]
                if e["domain"] == domain and entity(e) == subject and field in r["before_known"]:
                    result = r["before_known"][field]
                i -= 1
            return result
        history = self.fields.get(k, [])
        pos = bisect.bisect_right(history, end)-1
        if pos < 0:
            return None
        e = self.records[history[pos]]["event"]
        return cell(e, e["facts"][field])

    def relation(self, sequence, edge_id):
        end = bisect.bisect_right(self.sequences, sequence)-1
        history = self.edge_history.get(edge_id, [])
        pos = bisect.bisect_right(history, [end, float("inf")])-1
        if pos < 0:
            return None
        i, j = history[pos]
        return self.records[i]["relations"][j]

    def query(self, q):
        sequence = q["at_sequence"]
        if q["kind"] == "state":
            result = self.state_cell(sequence, q["domain"], q["entity"], q["field"])
            return result["value"] if result else None
        if q["kind"] == "state_evidence":
            return self.state_cell(sequence, q["domain"], q["entity"], q["field"])
        if q["kind"] == "event":
            i = self.event_ids.get(q["event_id"])
            if i is None or self.sequences[i] > sequence:
                return None
            return self.records[i]["event"]["facts"].get(q["field"])
        if q["kind"] == "relation":
            r = self.relation(sequence, q["edge_id"])
            if not r or r["status"] != "resolved":
                return None
            return r.get(q["field"])
        raise ValueError("Unknown query kind")
