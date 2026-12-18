"""Compare explicit-only and F2-context speech target resolution on a fixed synthetic set."""
from datetime import datetime, timezone
from hashlib import sha256
import argparse
import json
import math
from pathlib import Path
import statistics
import sys
import time
import uuid
from copy import deepcopy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
from pc_live_context import resolve_speech_target, subject
import pc_support_loop as loop
from unity_observation_pipeline import encode

DEFAULT_FIXTURE = ROOT / "docs" / "fixtures" / "speech-context-v1" / "cases.json"
ITERATIONS = 1000


def stats(values):
    ordered = sorted(values)
    return {"mean_us": round(statistics.mean(values), 3),
            "median_us": round(statistics.median(values), 3),
            "p95_us": round(ordered[math.ceil(.95 * len(ordered)) - 1], 3),
            "max_us": round(max(values), 3)}


def observed_token(case):
    trial = loop.study.Trial("speech-context-" + case["id"])
    for index, (part, _) in enumerate(case["held_parts"].items()):
        trial.offset = float(index) * .01
        trial.emit("operation", action="grab", actor_id="learner", object_id=part)
    rejections = case.get("recent_rejections")
    if rejections is None:
        rejection = case["latest_rejection"]
        rejections = [rejection] if rejection else []
    rejection_times = {}
    for rejection in rejections:
        if rejection["at_s"] <= case["at_s"]:
            trial.offset = float(rejection["at_s"])
            event_id = trial.emit("native", action="attachment_rejected", object_id=rejection["part"],
                                  target_id=rejection.get("target_id"))
            rejection_times[event_id] = float(rejection["at_s"])
    trial.offset = float(case["at_s"])
    utterance_id = "utterance-" + case["id"]
    trial.say("learner", utterance_id, case["text"])
    # Freeze exact timestamps independently of Trial's sequence-based clock.
    for row in trial.observations:
        row["observed_at_s"] = 0.0
        if row["event_id"] in rejection_times:
            row["observed_at_s"] = rejection_times[row["event_id"]]
        if row.get("utterance_id") == utterance_id:
            row["observed_at_s"] = float(case["at_s"])
    return loop.capture(trial.observations)


def score(cases):
    rows = []
    latencies = {"explicit_only": [], "f2_context": []}
    base_bytes = proposed_bytes = 0
    for case in cases:
        token = observed_token(case)
        context = token["f2"]["speech_context"]
        start = time.perf_counter_ns()
        baseline = subject(case["text"])
        baseline_us = (time.perf_counter_ns() - start) / 1000
        start = time.perf_counter_ns()
        resolution = resolve_speech_target(case["text"], context, token["at_s"])
        proposed_us = (time.perf_counter_ns() - start) / 1000
        proposed = resolution["part"] if resolution else None
        expected = case["expected_part"]
        proposed_token = deepcopy(token)
        base_token = deepcopy(token)
        del base_token["f2"]["speech_context"]
        base_size, proposed_size = len(encode(base_token)), len(encode(proposed_token))
        base_bytes += base_size
        proposed_bytes += proposed_size
        rows.append({"id": case["id"], "expected": expected, "explicit_only": baseline,
                     "f2_context": proposed, "target_basis": resolution["basis"] if resolution else "abstain",
                     "evidence_ids": resolution["evidence_ids"] if resolution else [],
                     "correct_explicit_only": baseline == expected,
                     "correct_f2_context": proposed == expected,
                     "payload_bytes_explicit_only": base_size,
                     "payload_bytes_f2_context": proposed_size,
                     "payload_bytes_added": proposed_size - base_size})
        latencies["explicit_only"].append(baseline_us)
        latencies["f2_context"].append(proposed_us)

    repeats = {"explicit_only": [], "f2_context": []}
    for case in cases:
        token = observed_token(case)
        context = token["f2"]["speech_context"]
        for _ in range(ITERATIONS):
            start = time.perf_counter_ns(); subject(case["text"])
            repeats["explicit_only"].append((time.perf_counter_ns() - start) / 1000)
            start = time.perf_counter_ns(); resolve_speech_target(case["text"], context, token["at_s"])
            repeats["f2_context"].append((time.perf_counter_ns() - start) / 1000)

    def metrics(key):
        return {"correct": sum(row[f"correct_{key}"] for row in rows), "total": len(rows),
                "accuracy": round(sum(row[f"correct_{key}"] for row in rows) / len(rows), 4),
                "resolved": sum(row[key] is not None for row in rows),
                "wrong_resolutions": sum(row[key] is not None and row[key] != row["expected"] for row in rows)}

    inferred = [row for row in rows if row["target_basis"] in
                ("single-observed-held-part", "recent-observed-attachment-rejection")]
    evidence_ok = sum(bool(row["evidence_ids"]) for row in inferred)
    return {"conditions": {"explicit_only": metrics("explicit_only"),
                           "f2_context": metrics("f2_context")},
            "payload": {"cases": len(rows), "explicit_only_bytes": base_bytes,
                        "f2_context_bytes": proposed_bytes, "added_bytes": proposed_bytes - base_bytes,
                        "added_percent": round(100 * (proposed_bytes - base_bytes) / base_bytes, 3)},
            "target_inference_evidence": {"contextual_resolutions": len(inferred),
                                          "with_event_evidence": evidence_ok,
                                          "evidence_rate": round(evidence_ok / len(inferred), 4) if inferred else None},
            "latency_us_per_resolution": {key: stats(values) for key, values in repeats.items()},
            "timing_scope": "Python resolver function only; excludes Token capture, JSON transport, AI generation, and Unity rendering",
            "iterations_per_case": ITERATIONS, "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    args = parser.parse_args()
    fixture_path = args.fixture if args.fixture.is_absolute() else ROOT / args.fixture
    fixture_bytes = fixture_path.read_bytes()
    fixture = json.loads(fixture_bytes)
    result = score(fixture["cases"])
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
    out = ROOT / "SceneTokenLogs" / f"speech-context-{run_id}"
    out.mkdir(parents=True)
    report = {"schema": "speech-context-evaluation/1", "run_id": run_id,
              "data_origin": fixture["data_origin"], "fixture_sha256": sha256(fixture_bytes).hexdigest(),
              "policy_sha256": sha256((ROOT / "Tools" / "pc_live_context.py").read_bytes()).hexdigest(),
              "policy": "explicit canonical label; else exactly one observed held part; else within-5s rejections must name one unique part; otherwise abstain",
              **result}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(out.relative_to(ROOT)), **{k: v for k, v in report.items() if k != "cases"},
                      "cases_file": str((out / "cases.json").relative_to(ROOT))}, ensure_ascii=False, indent=2))
    (out / "cases.json").write_text(json.dumps(result["cases"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
