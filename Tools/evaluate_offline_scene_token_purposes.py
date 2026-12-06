"""Measure purpose-specific offline projections and the loss of within-second poses."""
import argparse
from collections import Counter
import gzip
from math import dist, ceil
from pathlib import Path

from compare_offline_capture_representations import pack, timed, unpack, wire
from scene_token_experiment import write
from unity_observation_pipeline import encode, key, load_json, speech_part, state_roots

FIELDS = ("event_id", "observed_at_s", "kind", "action", "object_id", "target_id", "process_id", "process_state", "source")
CONTROL = {"relation", "gap", "resume"}
RULES = {
    "position": (set(), {"object"}),
    "operations": ({"operation"}, set()),
    "phase": (set(), {"process"}),
    "history": ({"operation", "process", "speech"} | CONTROL, set()),
    "speech_target": ({"speech"} | CONTROL, set()),
    "evidence": ({"operation"}, {"object", "process"}),
}


def roots(token, domains, selected_events):
    snapshot = token["snapshot"]
    cells = {k: v for k, v in snapshot["state_end"].items() if load_json(k)[0] in domains}
    ids = {eid for cell in cells.values() for eid in state_roots(cell)}
    if selected_events:
        for eid in snapshot["evidence"]:
            if eid in selected_events:
                ids.add(eid)
    return cells, {eid: row for eid, row in snapshot["evidence"].items() if eid in ids}


def project(packet, purpose):
    kinds, domains = RULES[purpose]
    frames = []
    for token in packet["tokens"]:
        original = token["snapshot"]
        events = [e for e in token["events"] if e["kind"] in kinds]
        if purpose == "speech_target":
            events.extend(e for e in token["events"] if e.get("action") in
                          {"speech_transcript", "speech_transcript_corrected", "speech_target_confirmed"})
        cells, backing = roots(token, domains, {row["event_id"] for row in events})
        if purpose == "speech_target":
            # The active relation may originate in an earlier frame.
            for relation in original["relations"].values():
                eid = relation["evidence_id"]
                backing[eid] = original["evidence"][eid]
        frames.append({**token, "events": sorted(events, key=lambda e: e["sequence"]),
                       "snapshot": {"state_end": cells, "relations": original["relations"] if purpose in
                                    {"speech_target", "history"} else {}, "evidence": backing}})
    meta = {k: v for k, v in packet["metadata"].items() if k != "offline_capture" or purpose == "speech_target"}
    return {**packet, "metadata": meta, "tokens": frames}


def query(packet, purpose=None):
    if purpose is None:
        return {name: query(packet, name) for name in RULES}
    frames = packet["tokens"]
    if purpose in {"position", "phase", "evidence"}:
        domains = RULES[purpose][1]
        results = []
        for token in frames:
            snapshot = token["snapshot"]
            cells = [(k, v) for k, v in snapshot["state_end"].items() if load_json(k)[0] in domains]
            for k, cell in sorted(cells):
                eid = cell["evidence_id"]
                results.append((token["at_s"], k, eid, eid in snapshot["evidence"]) if purpose == "evidence"
                               else (token["at_s"], k, cell["value"], eid))
        if purpose == "evidence":
            results.extend((e["event_id"], tuple(e[k] for k in FIELDS)) for token in frames
                           for e in token["events"] if e["kind"] == "operation")
        return results
    if purpose in {"operations", "history"}:
        return [tuple(e[k] for k in FIELDS) for token in frames for e in token["events"]
                if e["kind"] in RULES[purpose][0]]
    utterances = sorted({e["utterance_id"] for token in frames for e in token["events"] if e["kind"] == "speech"})
    final = frames[-1]
    return [(uid, speech_part(final["snapshot"], uid, final["at_s"])) for uid in utterances]


def indexed_answers(packet):
    """A conventional event-ID, entity/time and event-kind index on retained observations."""
    events = [e for token in packet["tokens"] for e in token["events"]]
    by_kind = {}
    states = {"pose": {}, "process": {}}
    positions, phases, evidence = [], [], []
    offset = 0
    for token in packet["tokens"]:
        at = token["at_s"]
        while offset < len(events) and events[offset]["observed_at_s"] <= at:
            row = events[offset]
            offset += 1
            kind = row["kind"]
            by_kind.setdefault(kind, []).append(row)
            if kind == "pose" and row["object_id"]:
                states[kind][key("object", row["object_id"], "position")] = (row["position"], row["event_id"])
            elif kind == "process":
                states[kind][key("process", row["process_id"], "state")] = (
                    row["process_state"] if row["known"] else None, row["event_id"])
        for target, kind in ((positions, "pose"), (phases, "process")):
            target.extend((at, k, v, eid) for k, (v, eid) in sorted(states[kind].items()))
        evidence.extend((at, k, eid, True) for k, (_, eid) in sorted((states["pose"] | states["process"]).items()))
    by_id = {e["event_id"]: e for e in events}
    operations = [tuple(e[k] for k in FIELDS) for e in by_kind.get("operation", [])]
    evidence.extend((row[0], tuple(by_id[row[0]][k] for k in FIELDS)) for row in operations)
    return {"position": positions, "phase": phases, "operations": operations, "evidence": evidence,
            "history": [tuple(e[k] for k in FIELDS) for e in events if e["kind"] in RULES["history"][0]],
            "operation_evidence_count": sum(row[0] in by_id for row in operations)}


def trajectory(full, compact):
    keys = {e["event_id"] for t in compact["tokens"] for e in t["events"] if e["kind"] == "pose"}
    latest = {}
    counts = Counter()
    errors = []
    for token in full["tokens"]:
        for e in token["events"]:
            if e["kind"] != "pose" or not e["object_id"]:
                continue
            obj = e["object_id"]
            position = tuple(e["position"][axis] for axis in ("x", "y", "z"))
            counts["object_samples"] += 1
            if e["event_id"] in keys:
                latest[obj] = position
                counts["retained_exact_observation_ids"] += 1
            elif obj in latest:
                errors.append(dist(position, latest[obj]))
                counts["removed_with_prior"] += 1
            else:
                counts["removed_without_prior"] += 1
    errors.sort()
    return {**counts, "held_removed_p95_m": errors[ceil(len(errors)*.95)-1] if errors else None,
            "held_removed_max_m": max(errors, default=None),
            "held_removed_nonzero": sum(e > 0 for e in errors)}


def size(payload):
    return {"json_bytes": len(payload), "gzip_bytes": len(gzip.compress(payload, mtime=0, compresslevel=6))}


def evaluate(source, packed_path, output):
    import unity_observation_pipeline as pipeline
    full = pipeline.produce(pipeline.read_observations(source), {})
    packed_c = packed_path.read_bytes()
    compact = unpack(load_json(packed_c))
    # Use the same source metadata in every factorial arm.
    full["metadata"] = compact["metadata"]
    full_plain, c_plain = encode(full), encode(compact)
    full_packed = wire(pack(full))
    assert unpack(load_json(full_packed)) == full
    raw_index, index_ms = timed(lambda: indexed_answers(full))
    raw_events = [e for token in full["tokens"] for e in token["events"]]
    by_entity = {}
    by_kind = {}
    event_index = {}
    for row_id, row in enumerate(raw_events):
        by_kind.setdefault(row["kind"], []).append(row_id)
        entity = row.get("object_id") or row.get("process_id") or row.get("actor_id")
        if entity:
            by_entity.setdefault(entity, []).append(row_id)
        event_index[row["event_id"]] = row_id
    indexed_size = size(wire({"events": raw_events, "by_kind": by_kind,
                              "by_entity_in_time_order": by_entity, "by_event_id": event_index}))
    index_match = {name: value == raw_index[name] for name, value in query(full).items() if name in raw_index}
    cases = {}
    cached = {}
    full_shared_size, compact_size = size(full_packed), size(packed_c)
    for purpose in RULES:
        expected, measured_full = timed(lambda: query(unpack(load_json(full_packed)), purpose), 1)
        if query(compact, purpose) != expected:
            raise ValueError(f"Common compact Token changed {purpose}")
        def prepare():
            return wire(pack(project(compact, purpose)))
        selected, generation = timed(prepare)
        restored, restoration = timed(lambda: query(unpack(load_json(selected)), purpose))
        if restored != expected:
            raise ValueError(f"Projection changed {purpose}")
        cases[purpose] = {"results": len(restored), "matches": len(expected), "purpose_generation_ms": generation,
                          "purpose_restore_and_query_ms": restoration, "all_restore_and_query_ms": measured_full,
                          "all": full_shared_size, "all_purpose_compact": compact_size, "purpose": size(selected),
                          "known": sum(item[1]["status"] == "known" for item in restored) if
                                   purpose == "speech_target" else None}
        cached[purpose] = selected
    output.mkdir(parents=True)
    for purpose, selected in cached.items():
        (output / f"{purpose}.json").write_bytes(selected)
    write(output / "evaluation.json", {"purpose": cases, "trajectory": trajectory(full, compact),
          "factorial": {"all_plain": size(full_plain), "all_shared": size(full_packed),
                        "selected_plain": size(c_plain), "selected_shared": size(packed_c)},
          "indexed_log": {"answer_matches": index_match, "construct_and_query_ms": index_ms, "indexed_json": indexed_size,
                          "speech_target": "not evaluated by this baseline; no observed speech relation"},
          "wav_semantics_measured": False})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("packed", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    evaluate(args.source, args.packed, args.output)
