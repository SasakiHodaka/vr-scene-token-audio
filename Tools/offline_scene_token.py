"""AVSP/1 offline ablation. No Unity, hardware, inference, or support policy.

Queries/expected answers are evaluator-only; generation accepts observations only.
"""
import argparse
import copy
import hashlib
import json
import math
import platform
import statistics
import time
from pathlib import Path

SCHEMA = "scene-token-avsp/1"
EXTENDED_SCHEMA = "scene-token-avsp/1.1"
FIELDS = {
    "audio": {"speaker_id", "utterance_id", "speaking", "event"},
    "spatial": {"source_position_m", "listener_position_m", "distance_m",
                "direction_listener", "occlusion"},
    "operation": {"actor_id", "object_id", "target_id", "event", "position_m"},
    "process": {"process_id", "state", "progress", "evidence_id"},
}
CONDITIONS = {"C1": ("audio", "spatial"), "C2": ("audio", "spatial", "operation"),
              "C3": tuple(FIELDS)}
META = {"event_id", "sequence", "occurred_at_s", "observed_at_s", "domain", "facts"}


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"),
                      sort_keys=True, allow_nan=False).encode("utf-8")


def load_json(value):
    def pairs(items):
        result = {}
        for key, item in items:
            if key in result:
                raise ValueError("Duplicate JSON key: " + key)
            result[key] = item
        return result
    def invalid(value):
        raise ValueError("Nonstandard JSON number: " + value)
    return json.loads(value, object_pairs_hook=pairs, parse_constant=invalid)


def number(value, lower=0, upper=float("inf")):
    return type(value) in (int, float) and math.isfinite(value) and lower <= value <= upper


def validate(document):
    if set(document) != {"schema", "provenance", "session_id", "clock_id", "coordinate_frame", "events"}:
        raise ValueError("Unexpected/missing document fields")
    if document["schema"] not in (SCHEMA, EXTENDED_SCHEMA) or document["provenance"] not in ("synthetic", "measured", "unity_pc_automation"):
        raise ValueError("Invalid schema/provenance")
    if document["coordinate_frame"] != "unity_world_m_listener_local_direction":
        raise ValueError("Unsupported coordinate frame")
    if any(not isinstance(document[k], str) or not document[k].strip() for k in ("session_id", "clock_id")):
        raise ValueError("Session and clock required")
    if not isinstance(document["events"], list):
        raise ValueError("Events array required")
    seen, last_sequence, last_observed = set(), 0, 0
    for e in document["events"]:
        if set(e) != META or e["domain"] not in FIELDS:
            raise ValueError("Invalid event fields/domain")
        if not isinstance(e["event_id"], str) or not e["event_id"].strip() or e["event_id"] in seen:
            raise ValueError("Invalid/duplicate event ID")
        if type(e["sequence"]) is not int or e["sequence"] <= last_sequence:
            raise ValueError("Sequences must increase; gaps are allowed")
        observed, occurred = e["observed_at_s"], e["occurred_at_s"]
        if not number(observed) or observed < last_observed or (occurred is not None and not number(occurred, 0, observed)):
            raise ValueError("Invalid observation/event clock order")
        f = e["facts"]
        if not isinstance(f, dict) or not f or not set(f) <= FIELDS[e["domain"]]:
            raise ValueError("Invalid domain facts")
        for key, value in f.items():
            if value is None:
                continue  # Explicit unknown clears a previous value.
            if key in ("source_position_m", "listener_position_m", "position_m", "direction_listener"):
                if not isinstance(value, list) or len(value) != 3 or not all(number(v, -float("inf")) for v in value):
                    raise ValueError("Invalid vector")
                if key == "direction_listener" and not (sum(v*v for v in value) == 0 or abs(sum(v*v for v in value)-1) <= .002):
                    raise ValueError("Direction must be unit length or zero")
            elif key in ("distance_m", "progress", "occlusion"):
                if not number(value, 0, float("inf") if key == "distance_m" else 1):
                    raise ValueError("Invalid numeric fact")
            elif key == "speaking":
                if type(value) is not bool:
                    raise ValueError("speaking must be boolean")
            elif not isinstance(value, str) or not value.strip():
                raise ValueError("Invalid string fact")
        enums = {"audio": {"event": {"start", "end", "snapshot"}},
                 "operation": {"event": {"grab", "release", "move", "attach", "detach", "snapshot"}},
                 "process": {"state": {"not_started", "started", "completed", "blocked"}}}
        if document["schema"] == EXTENDED_SCHEMA:
            enums["operation"]["event"].add("grab_failed")
            enums["process"]["state"].add("paused")
        for key, values in enums.get(e["domain"], {}).items():
            if f.get(key) is not None and f[key] not in values:
                raise ValueError("Invalid event/state enum")
        identity = {"audio": ("speaker_id", "utterance_id"), "spatial": (),
                    "operation": ("object_id",), "process": ("process_id",)}[e["domain"]]
        if any(not isinstance(f.get(k), str) or not f[k].strip() for k in identity):
            raise ValueError("Entity identity required")
        if e["domain"] == "audio" and any("/" in f[k] for k in identity):
            raise ValueError("Audio IDs must not contain the entity separator /")
        seen.add(e["event_id"])
        last_sequence, last_observed = e["sequence"], observed
    return document


def generate(observations, condition):
    validate(observations)
    domains = CONDITIONS[condition]
    result = {k: copy.deepcopy(v) for k, v in observations.items() if k != "events"}
    result["events"] = [copy.deepcopy(e) for e in observations["events"] if e["domain"] in domains]
    return {"condition": condition, "observations": result}


def restore(wire):
    payload = load_json(wire)
    if set(payload) != {"condition", "observations"} or payload["condition"] not in CONDITIONS:
        raise ValueError("Invalid wire envelope")
    doc = validate(payload["observations"])
    if any(e["domain"] not in CONDITIONS[payload["condition"]] for e in doc["events"]):
        raise ValueError("Condition contains forbidden domain")
    return doc


def entity(event):
    facts, domain = event["facts"], event["domain"]
    if domain == "audio":
        return facts["speaker_id"] + "/" + facts["utterance_id"]
    return facts.get({"spatial": "unused", "operation": "object_id", "process": "process_id"}[domain], "pair")


def answer(document, query):
    # Apply only explicitly observed patches, never infer completion from attach/speech.
    state = {}
    for event in document["events"]:
        if event["sequence"] > query["at_sequence"]:
            break
        if event["domain"] == query["domain"] and entity(event) == query["entity"]:
            state.update(event["facts"])
    return state.get(query["field"])


def validate_queries(queries):
    ids = set()
    for q in queries:
        if set(q) != {"query_id", "at_sequence", "domain", "entity", "field", "expected"}:
            raise ValueError("Invalid query fields")
        if q["domain"] not in FIELDS or q["field"] not in FIELDS[q["domain"]]:
            raise ValueError("Invalid query domain/field")
        if type(q["at_sequence"]) is not int or q["at_sequence"] < 1:
            raise ValueError("Invalid query checkpoint")
        if any(not isinstance(q[k], str) or not q[k].strip() for k in ("query_id", "entity")) or q["query_id"] in ids:
            raise ValueError("Invalid query identity")
        ids.add(q["query_id"])
    if not ids:
        raise ValueError("Nonempty queries required")


def equal(actual, expected):
    if type(actual) is not type(expected) and not (type(actual) in (float, int) and type(expected) in (float, int)):
        return False
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(equal(a, b) for a, b in zip(actual, expected))
    if type(expected) in (float, int):
        return math.isclose(actual, expected, abs_tol=1e-6, rel_tol=0)
    return actual == expected


def evaluate(document, queries, repeats=20, warmups=3):
    validate(document)
    validate_queries(queries)
    if type(repeats) is not int or not 1 <= repeats <= 1000 or not 0 <= warmups <= 100:
        raise ValueError("Invalid benchmark repetitions")
    references = [{k: v for k, v in q.items() if k != "expected"} for q in queries]
    timings, outputs, payloads = {c: [] for c in CONDITIONS}, {}, {}
    for repeat in range(-warmups, repeats):
        for condition in (tuple(CONDITIONS) if repeat % 2 == 0 else tuple(reversed(CONDITIONS))):
            t0 = time.perf_counter_ns()
            token = generate(document, condition)
            t1 = time.perf_counter_ns()
            wire = encode(token)
            t2 = time.perf_counter_ns()
            restored = restore(wire)
            t3 = time.perf_counter_ns()
            answers = [answer(restored, q) for q in references]
            t4 = time.perf_counter_ns()
            if repeat >= 0:
                timings[condition].append([(t1-t0)/1e6, (t2-t1)/1e6, (t3-t2)/1e6, (t4-t3)/1e6, (t4-t0)/1e6])
            outputs[condition], payloads[condition] = (restored, answers), wire
    report = {"schema": document["schema"], "provenance": document["provenance"],
              "input_sha256_canonical": hashlib.sha256(encode(document)).hexdigest(),
              "queries_sha256_canonical": hashlib.sha256(encode(queries)).hexdigest(),
              "python": platform.python_version(), "platform": platform.platform(),
              "repeats": repeats, "warmups": warmups, "conditions": {}}
    known = [i for i, q in enumerate(queries) if q["expected"] is not None]
    for condition, (restored, answers) in outputs.items():
        original = [e for e in document["events"] if e["domain"] in CONDITIONS[condition]]
        facts = [(e["event_id"], k, v) for e in document["events"] for k, v in e["facts"].items() if v is not None]
        decoded = {e["event_id"]: e for e in restored["events"]}
        retained = sum(eid in decoded and k in decoded[eid]["facts"] and equal(decoded[eid]["facts"][k], v) for eid, k, v in facts)
        correct = sum(equal(answers[i], queries[i]["expected"]) for i in known)
        def query_group(indexes):
            hits = sum(equal(answers[i], queries[i]["expected"]) for i in indexes)
            return {"correct": hits, "total": len(indexes),
                    "accuracy": hits/len(indexes) if indexes else None}
        within = [i for i in known if queries[i]["domain"] in CONDITIONS[condition]]
        shared = [i for i in known if queries[i]["domain"] in CONDITIONS["C1"]]
        domains = {}
        for domain in FIELDS:
            indexes = [i for i in known if queries[i]["domain"] == domain]
            hits = sum(equal(answers[i], queries[i]["expected"]) for i in indexes)
            domains[domain] = {"correct": hits, "total": len(indexes), "accuracy": hits/len(indexes) if indexes else None}
        report["conditions"][condition] = {
            "payload_bytes_utf8": len(payloads[condition]), "events": len(restored["events"]),
            "projected_roundtrip_exact": original == restored["events"],
            "known_facts_retained": retained, "known_facts_total": len(facts),
            "known_fact_retention": retained/len(facts) if facts else None,
            "required_correct": correct, "required_total": len(known),
            "required_information_retention": correct/len(known) if known else None,
            "state_accuracy_by_domain": domains,
            "within_condition_state_accuracy": query_group(within),
            "shared_audio_spatial_state_accuracy": query_group(shared),
            "unsupported_domain_known_queries": len(known)-len(within),
            "unknown_expected_queries": len(queries)-len(known),
            "unexpected_known_for_unknown": sum(answers[i] is not None for i, q in enumerate(queries) if q["expected"] is None),
            "answers": [{"query_id": q["query_id"], "actual": a, "expected": q["expected"],
                         "correct": equal(a, q["expected"]) if q["expected"] is not None else None}
                        for q, a in zip(queries, answers)],
            "timing_ms": {name: {"median": statistics.median(row[j] for row in timings[condition]),
                                  "p95": sorted(row[j] for row in timings[condition])[math.ceil(.95*repeats)-1]}
                          for j, name in enumerate(("generate_validate", "encode", "decode_validate", "query", "total"))},
            "timing_samples_ms": timings[condition]}
    return report, payloads


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("observations", type=Path)
    p.add_argument("queries", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--repeats", type=int, default=20)
    args = p.parse_args()
    doc, queries = [load_json(f.read_text(encoding="utf-8-sig")) for f in (args.observations, args.queries)]
    report, wires = evaluate(doc, queries, args.repeats)
    report["source_files_sha256"] = {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in (args.observations, args.queries)}
    args.output.mkdir(parents=True, exist_ok=False)
    for condition, wire in wires.items():
        (args.output / (condition + ".json")).write_bytes(wire)
        (args.output / (condition + "-restored.json")).write_bytes(encode(restore(wire)))
    (args.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps({c: {k: row[k] for k in ("payload_bytes_utf8", "required_correct", "required_total")} for c, row in report["conditions"].items()}))


if __name__ == "__main__":
    main()
