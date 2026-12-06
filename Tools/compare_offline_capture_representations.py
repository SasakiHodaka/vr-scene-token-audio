"""Reproduce the A/B/C offline Scene Token comparison for the two saved sessions."""
import argparse
from array import array
from collections import Counter
from hashlib import sha256
import gzip
import json
from math import ceil
from pathlib import Path
from statistics import median
import subprocess
import sys
from time import perf_counter_ns
import wave

from run_scene_token_session import asr_command
from scene_token_experiment import audio_diagnostics, write
from scene_token_offline_capture import compact_observations
from unity_observation_pipeline import (ObservationTokenBuilder, encode, key, load_json, produce,
                                        read_observations, reduce, speech_part, state_roots)


def wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def pack(packet):
    event_table = {}
    frames = []
    for token in packet["tokens"]:
        snapshot = token["snapshot"]
        for event in [*token["events"], *snapshot["evidence"].values()]:
            prior = event_table.setdefault(event["event_id"], event)
            if prior != event:
                raise ValueError("Nonunique observation payload")
        frames.append({**token, "events": [e["event_id"] for e in token["events"]],
                       "snapshot": {**snapshot, "evidence": sorted(snapshot["evidence"])}})
    columns = sorted({field for row in event_table.values() for field in row})
    # Presence masks distinguish absent fields from values such as null or "".
    events = [[eid, sum(1 << i for i, field in enumerate(columns) if field in row),
               [row[field] for field in columns if field in row]] for eid, row in event_table.items()]
    return {"schema": "scene-token-offline-packed/1", "column_names": columns, "observations": events,
            "token_schema": packet["schema"], "metadata": packet["metadata"], "frames": frames}


def unpack(packed):
    columns = packed["column_names"]
    events = {eid: dict(zip((name for i, name in enumerate(columns) if mask & (1 << i)), values, strict=True))
              for eid, mask, values in packed["observations"]}
    frames = [{**t, "events": [events[eid] for eid in t["events"]],
               "snapshot": {**t["snapshot"], "evidence": {eid: events[eid] for eid in t["snapshot"]["evidence"]}}}
              for t in packed["frames"]]
    return {"schema": packed["token_schema"], "metadata": packed["metadata"], "tokens": frames}


def timed(function, repetitions=3):
    measurements = []
    for _ in range(repetitions):
        start = perf_counter_ns()
        value = function()
        measurements.append((perf_counter_ns() - start) / 1e6)
    return value, round(median(measurements), 3)


def audio_evidence(source, records, packet):
    diagnostics = audio_diagnostics(source.parent, records, packet)
    for utterance in diagnostics["utterances"]:
        markers = [row for row in records if row["kind"] == "speech"
                   and (row["actor_id"], row["utterance_id"]) == (utterance["actor_id"], utterance["utterance_id"])]
        utterance["markers"] = [{k: r[k] for k in ("event_id", "action", "observed_at_s", "source")} for r in markers]
        if len(markers) == 2:
            lower, upper = (r["observed_at_s"] for r in markers)
            utterance["work_context"] = {
                "alignment": "manual_marker_interval" if markers[0]["source"] == "manual_speech_marker" else "observed_marker_interval",
                "operation_or_process_events_in_interval": [r["event_id"] for r in records
                    if r["kind"] in ("operation", "process") and lower <= r["observed_at_s"] <= upper]}
        for clip in utterance["clips"]:
            path = source.parent / "speech-audio" / clip["file"]
            payload = path.read_bytes()
            clip["sha256"] = sha256(payload).hexdigest()
            with wave.open(str(path), "rb") as stream:
                size = stream.getframerate() * stream.getnchannels() // 2
                samples = array("h", stream.readframes(stream.getnframes()))
                if sys.byteorder != "little":
                    samples.byteswap()
            blocks = [samples[i:i+size] for i in range(0, len(samples), size)]
            peaks = [max(map(abs, block)) for block in blocks]
            clip["strongest_half_second_from_wav_start_s"] = peaks.index(max(peaks)) / 2
            process = subprocess.run(asr_command("ja-JP"), input=payload, capture_output=True, timeout=30)
            clip["windows_asr"] = {"status": "unverified_text" if process.returncode == 0 else
                                    "unrecognized" if b"No utterance was recognized" in process.stderr else "failed",
                                    "text": process.stdout.decode("utf-8").strip() or None}
        utterance["direct_semantics"] = {"status": "unmeasured", "reason": "no_local_audio_semantic_model",
                                         "intent": None, "target": None}
    return diagnostics


def observed_oracle(records):
    latest_position, latest_process, operations = {}, {}, []
    boundaries = {}
    index = 0
    for at in range(ceil(records[-1]["observed_at_s"]) + 1):
        while index < len(records) and records[index]["observed_at_s"] <= at:
            row = records[index]
            index += 1
            event = row["event_id"]
            if row["kind"] == "pose" and row.get("object_id"):
                latest_position[row["object_id"]] = (row["position"], event)
            elif row["kind"] == "process" and row["known"]:
                latest_process[row["process_id"]] = (row["process_state"], event)
            elif row["kind"] == "operation":
                operations.append(tuple(row[field] for field in ("event_id", "action", "object_id", "target_id", "observed_at_s")))
        boundaries[at] = (latest_position.copy(), latest_process.copy())
    return boundaries, operations


def score(packet, expected, utterances):
    boundaries, expected_operations = expected
    totals = Counter()
    operations = []
    for token in packet["tokens"]:
        at = token["at_s"]
        snapshot = token["snapshot"]
        positions, processes = boundaries[at]
        for category, values, domain, field in (
            ("position", positions, "object", "position"), ("phase", processes, "process", "state")
        ):
            for entity, (value, evidence) in values.items():
                cell = snapshot["state_end"].get(key(domain, entity, field))
                totals[category + "_queries"] += 1
                if not cell or cell["value"] is None:
                    totals[category + "_holds"] += 1
                elif cell["value"] == value:
                    totals[category + "_matches"] += 1
                else:
                    totals[category + "_mismatches"] += 1
                totals["roots_expected"] += 1
                totals["roots_retained"] += bool(cell and cell["evidence_id"] == evidence and evidence in snapshot["evidence"])
        for row in token["events"]:
            if row["kind"] == "operation":
                operations.append(tuple(row[field] for field in ("event_id", "action", "object_id", "target_id", "observed_at_s")))
    expected_by_id = {op[0]: op for op in expected_operations}
    actual_by_id = {op[0]: op for op in operations}
    totals["operation_expected"] = len(expected_by_id)
    totals["operation_exact"] = sum(actual_by_id.get(eid) == op for eid, op in expected_by_id.items())
    totals["operation_unrecovered"] = len(expected_by_id.keys() - actual_by_id.keys())
    totals["operation_mismatches"] = sum(expected_by_id.get(eid) != op for eid, op in actual_by_id.items())
    totals["roots_expected"] += len(expected_by_id)
    totals["roots_retained"] += len(expected_by_id.keys() & actual_by_id.keys())
    final = packet["tokens"][-1]
    speech = {utterance: {"target": speech_part(final["snapshot"], utterance, final["at_s"]),
                          "intent": {"status": "hold", "reason": "unverified_semantic_evidence"}}
              for utterance in utterances}
    return {"observation_agreement": dict(totals), "speech": speech,
            "independent_accuracy": None, "independent_false_assertions": None}


def restore_raw(source_bytes):
    """Scan JSONL directly for the requested boundary states and operations."""
    rows = iter(load_json(line) for line in source_bytes.splitlines() if line.strip())
    event = next(rows)
    builder = ObservationTokenBuilder(event, {})
    snapshot = builder.snapshot
    tokens = []
    evidence = set()
    at = 0
    while event is not None:
        operations = []
        while event is not None and event["observed_at_s"] <= at:
            reduce(snapshot, event, builder.meta)
            evidence.add(event["event_id"])
            if event["kind"] == "operation":
                operations.append(event)
            event = next(rows, None)
        state = snapshot["state_end"].copy()
        roots = {eid for cell in state.values() for eid in state_roots(cell)}
        tokens.append({"at_s": at, "events": operations,
                       "snapshot": {**snapshot, "state_end": state, "relations": snapshot["relations"].copy(),
                                    "evidence": roots & evidence}})
        at += 1
    return {"tokens": tokens}


def evaluate(source, out):
    source_bytes = source.read_bytes()
    records = read_observations(source)
    if records[-1]["kind"] != "session_end":
        raise ValueError("Closed capture required")
    baseline, b_generate = timed(lambda: encode(produce(records, {})))
    full = load_json(baseline)
    audio = audio_evidence(source, records, full)
    markers = audio["utterances"]
    ids = [entry["utterance_id"] for entry in markers]

    def encode_c():
        packet = produce(compact_observations(records), {})
        packet["metadata"]["offline_capture"] = {"audio_references": markers}
        return packet, wire(pack(packet))

    (compact, compact_bytes), c_generate = timed(encode_c)
    if unpack(load_json(compact_bytes)) != compact:
        raise ValueError("Packed Token did not round-trip")
    expected = observed_oracle(records)
    variants = {"A": (source_bytes, 0.0, lambda: restore_raw(source_bytes)),
                "B": (baseline, b_generate, lambda: load_json(baseline)),
                "C": (compact_bytes, c_generate, lambda: unpack(load_json(compact_bytes)))}
    comparison = {}
    for label, (payload, generation, restore) in variants.items():
        def reconstruct():
            return score(restore(), expected, ids)
        validation, elapsed = timed(reconstruct)
        comparison[label] = {"json_bytes": len(payload), "gzip_bytes": len(gzip.compress(payload, compresslevel=6, mtime=0)),
                             "generation_ms": generation, "restoration_and_query_ms": elapsed, **validation}
    for label in ("B", "C"):
        if comparison[label]["observation_agreement"] != comparison["A"]["observation_agreement"]:
            raise ValueError("Recorded work evidence changed")
    for left, right in zip(full["tokens"], compact["tokens"], strict=True):
        for field in ("state_end", "process_states", "relations"):
            if left["snapshot"][field] != right["snapshot"][field]:
                raise ValueError(f"Snapshot changed: {left['at_s']} {field}")
    prior = encode(compact)
    event_rows = [row for token in compact["tokens"] for row in token["events"]]
    id_fields = ("event_id", "session_id", "clock_id", "actor_id", "object_id", "target_id", "source_event_id")
    event_id_value_bytes = sum(len(wire(row[field])) for row in event_rows for field in id_fields if field in row)
    out.mkdir(parents=True)
    (out / "scene-token-packed.json").write_bytes(compact_bytes)
    (out / "scene-token.json").write_bytes(prior)
    audit = {
        "prior_compact_bytes": len(prior), "generation_ms_median_of": 3,
        "baseline_token_sections_bytes": {
             "events": sum(len(encode(t["events"])) for t in full["tokens"]),
             "snapshot_evidence": sum(len(encode(t["snapshot"]["evidence"])) for t in full["tokens"]),
             "snapshot_without_evidence": sum(len(encode({k: v for k, v in t["snapshot"].items() if k != "evidence"}))
                                              for t in full["tokens"])},
        "compact_minified_without_packing_bytes": len(wire(compact)),
        "compact_token_sections_bytes": {
            "events": sum(len(encode(t["events"])) for t in compact["tokens"]),
            "snapshot_evidence": sum(len(encode(t["snapshot"]["evidence"])) for t in compact["tokens"]),
            "snapshot_without_evidence": sum(len(encode({k: v for k, v in t["snapshot"].items() if k != "evidence"}))
                                            for t in compact["tokens"])},
        "compact_event_identifier_value_bytes_subset_of_events": event_id_value_bytes,
        "baseline_observation_kinds": dict(Counter(row["kind"] for row in records)),
        "compact_observation_kinds": dict(Counter(e["kind"] for t in compact["tokens"] for e in t["events"])),
    }
    write(out / "evaluation.json", {"source_sha256": sha256(source_bytes).hexdigest(),
          "session_id": records[0]["session_id"], "tokens": len(full["tokens"]), "comparison": comparison,
          "size_audit": audit, "audio": audio, "live_capture_load": None})
    print(out, {label: row["json_bytes"] for label, row in comparison.items()}, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    evaluate(args.source, args.output)
