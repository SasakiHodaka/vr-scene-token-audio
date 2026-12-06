"""Replay a closed Quest trial and compare coverage with optional persona captures."""

import argparse
import csv
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from evaluate_quest_video_observations import evaluate_files as evaluate_video
from run_quest_research_trial import describe, inspect_capture
from scene_token_composition_view import AXES, project, state_field
from scene_token_question_projection import project_questions
from scene_token_work_forecast import forecast
from unity_observation_pipeline import Receiver, deliver, encode, load_json, produce, read_observations


def restore_capture(records, packet):
    """Reuse one receiver per delivery; avoid decoding the same history for every query."""
    parts = sorted({event["object_id"] for event in records
                    if event["kind"] == "operation" and event.get("object_id")})
    phases = sorted({event["process_id"] for event in records if event["kind"] == "process"})
    queries = [{"kind": "history"}]
    queries.extend({"kind": "state", "domain": domain, "entity": part, "field": field}
                   for part in parts for domain, field in (
                       ("object", "position"), ("object", "rotation"), ("operation", "last_action"),
                       ("attachment", "connection"),
                   ))
    queries.extend({"kind": "state", "domain": "process", "entity": phase, "field": "state"} for phase in phases)
    head_ids = sorted({event.get("actor_id") for event in records
                       if event.get("action") == "actor_orientation" and event.get("actor_id")})
    queries.extend({"kind": "state", "domain": "actor", "entity": actor, "field": "rotation"} for actor in head_ids)
    hands = sorted({event.get("subject_id") for event in records
                    if event.get("action") == "hand_pose" and event.get("subject_id")})
    queries.extend({"kind": "state", "domain": "xr_hand", "entity": hand, "field": "pose"} for hand in hands)
    result = {}
    at = len(packet["tokens"]) - 1
    for condition in ("F", "W", "R"):
        delivery = deliver(packet, condition, at)
        if delivery is not None:
            receiver = Receiver(encode(delivery))
            result[condition] = [{"query": query, "answer": receiver.query(query)} for query in queries]
    return result


def compare_tracking(packet):
    delivery = deliver(packet, "F", len(packet["tokens"]) - 1)
    states = delivery["tokens"][-1]["snapshot"]["state_end"]
    queries = []
    for address in states:
        if state_field(address) == "tracking":
            domain, entity, field = load_json(address)
            queries.append({"kind": "state", "domain": domain, "entity": entity, "field": field})
    if not queries:
        return None
    result = {"reference": "same recorded observations", "queries": len(queries), "variants": {}}
    for name, fields in (("baseline", set(AXES)), ("with_tracking", set(AXES) | {"tracking"})):
        start = perf_counter_ns()
        wire = encode(project(delivery, fields))
        receiver = Receiver(wire)
        answers = [receiver.query(query) for query in queries]
        result["variants"][name] = {
            "known": sum(answer["status"] == "known" for answer in answers),
            "traced_known": sum(answer["status"] == "known" and answer["trace_complete"] for answer in answers),
            "bytes": len(wire), "project_encode_restore_ms": (perf_counter_ns() - start) / 1e6,
        }
    return result


def tracking_cadence(records):
    entity_fields = {
        "object_orientation": "object_id", "actor_orientation": "actor_id", "hand_pose": "subject_id",
    }
    streams = defaultdict(list)
    for record in records:
        action = record.get("action")
        if action in entity_fields and record.get(entity_fields[action]):
            streams[(action, record[entity_fields[action]])].append(record)
    result = []
    for (action, entity), samples in sorted(streams.items()):
        times = [sample["observed_at_s"] for sample in samples]
        intervals = [later - earlier for earlier, later in zip(times, times[1:])]
        result.append({
            "action": action, "entity": entity, "samples": len(samples),
            "unknown_samples": sum(sample.get("known") is False for sample in samples),
            "first_sample_s": times[0], "last_sample_s": times[-1],
            "median_interval_s": median(intervals) if intervals else None,
            "max_interval_s": max(intervals, default=None),
        })
    return result


def capture_summary(records):
    operations = [event for event in records if event["kind"] == "operation"]
    times = [event["observed_at_s"] for event in operations]
    gaps = [b - a for a, b in zip(times, times[1:])]
    motion = Counter()
    for event in records:
        if event["kind"] == "pose":
            category = "object_position" if event.get("object_id") else "actor_position"
            motion[category] += 1
            if event.get("source") == "tracked_head_pose":
                motion["head_position"] += 1
        if event.get("action") in ("object_orientation", "actor_orientation", "hand_pose"):
            motion[event["action"]] += 1
    return {
        "operation_count": len(operations), "operation_actions": dict(Counter(e["action"] for e in operations)),
        "operation_order": [e["action"] for e in operations],
        "median_operation_interval_s": median(gaps) if gaps else None,
        "distinct_operated_parts": len({e.get("object_id") for e in operations if e.get("object_id")}),
        "transcripts": sum(e.get("action") == "speech_transcript" for e in records),
        "distinct_observed_processes": len({e["process_id"] for e in records if e["kind"] == "process"}),
        "process_transitions": [
            {k: e[k] for k in ("event_id", "observed_at_s", "process_id", "process_state")}
            for e in records if e["kind"] == "process"
        ],
        "spatial_samples": {key: motion[key] for key in (
            "object_position", "actor_position", "head_position", "object_orientation", "actor_orientation", "hand_pose"
        )},
        "detailed_tracking_cadence": tracking_cadence(records),
    }


def performance_summary(path, warmup):
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    if not rows:
        raise ValueError("Empty performance CSV")
    start = float(rows[0]["observed_at_s"])
    samples = [row for row in rows if row.get("kind") == "sample"
               and float(row["observed_at_s"]) >= start + warmup]
    result = {}
    for field in ("fps", "cpu_frame_ms", "gpu_frame_ms"):
        values = sorted(float(row[field]) for row in samples if row.get(field) and math.isfinite(float(row[field])))
        result[field] = {"samples": len(values), "median": median(values) if values else None,
                         "p95": values[math.ceil(len(values) * .95) - 1] if values else None}
    return {"source": describe(path), "association": "operator_selected_same_trial",
            "warmup_s": warmup, "metrics": result, "compositor_drop_or_reprojection": None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--performance", type=Path)
    parser.add_argument("--persona", type=Path, action="append", default=[])
    parser.add_argument("--warmup-s", type=float, default=15)
    parser.add_argument("--purpose-evaluation", action="store_true")
    parser.add_argument("--video", type=Path)
    parser.add_argument("--video-reference", type=Path, help="Frozen independent video annotation")
    parser.add_argument("--config", type=Path, help="Optional declared workflow and observation configuration")
    args = parser.parse_args()
    if (args.video is None) != (args.video_reference is None):
        parser.error("--video and --video-reference must be supplied together")
    records = read_observations(args.observations)
    if records[-1]["kind"] != "session_end":
        parser.error("Stop the trial and wait for session_end before analyzing")
    if not math.isfinite(args.warmup_s) or args.warmup_s < 0:
        parser.error("--warmup-s must be finite and nonnegative")
    capture = inspect_capture(args.observations, observations=records)
    if capture["execution_mode"] != "unity_runtime_unverified" or capture["automation_markers"]:
        parser.error("The primary input must be a normal Unity capture without automation markers")
    video_report = None
    if args.video is not None:
        try:
            video_report = evaluate_video(args.observations, args.video, args.video_reference, records=records)
        except (ValueError, OSError) as error:
            parser.error(str(error))
    performance = performance_summary(args.performance, args.warmup_s) if args.performance else None
    comparison = [{"source": describe(path), **capture_summary(read_observations(path))} for path in args.persona]
    args.output.mkdir(parents=True, exist_ok=False)
    config = load_json(args.config.read_bytes()) if args.config else {}
    packet = produce(records, config)
    roundtrip = [event for token in packet["tokens"] for event in token["events"]] == records
    if not roundtrip:
        raise ValueError("Scene Token did not preserve the capture")
    (args.output / "scene-token.json").write_bytes(encode(packet))
    questions = project_questions(records)
    (args.output / "question-projections.json").write_bytes(encode(questions))
    purpose_status = "not_requested"
    tracking_comparison = None
    if args.purpose_evaluation:
        if capture["declared_source_gaps"]:
            purpose_status = "held_due_to_declared_capture_gap"
        else:
            restored = restore_capture(records, packet)
            (args.output / "purpose-restoration.json").write_bytes(encode(restored))
            tracking_comparison = compare_tracking(packet)
            full = deliver(packet, "F", len(packet["tokens"]) - 1)
            (args.output / "workflow-forecast.json").write_bytes(encode(forecast(Receiver(encode(full)))))
            purpose_status = "restored_from_observation_log"
    video_summary = None
    if video_report is not None:
        report_name = "video-operation-coverage.json"
        (args.output / report_name).write_bytes(encode(video_report))
        video_summary = {
            "report": report_name,
            "reviewed_operations": video_report["reviewed_operations"],
            "matched_operations": len(video_report["matched"]),
            "unmatched_observations": len(video_report["unmatched_observation_ids"]),
            "coverage": video_report["coverage"],
        }
    summary = {
        "capture": capture, "source": describe(args.observations), "work": capture_summary(records),
        "hypothesized_question_count": len(questions), "performance": performance,
        "persona_comparison": comparison, "tokens": len(packet["tokens"]),
        "observation_roundtrip_exact": roundtrip,
        "purpose_evaluation": purpose_status, "independent_video_annotation": video_summary,
        "tracking_projection_comparison": tracking_comparison,
    }
    (args.output / "capture-summary.json").write_bytes(encode(summary))
    print(f"{capture['observations']} observations, {summary['tokens']} Scene Tokens")


if __name__ == "__main__":
    main()
