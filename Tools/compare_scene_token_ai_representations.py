"""Development comparison of R1-R4 AI input representations.

Inputs are built only from observed fixture layers. The annotation file is read
only after inference for scoring. The two task framings are kept separate.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from time import perf_counter

import local_agent_team as team
from compare_pc_ai_context_cases import FIELDS, _expected


ROOT = Path(__file__).resolve().parents[1]
CONDITIONS = ("R1_observations", "R2_plus_work_conditions",
              "R3_plus_derived_relations", "R4_plus_rule_facts")
TRACKS = ("question_answering", "autonomous_support")
SYSTEM = ("Interpret only the provided observations and derived facts. Keep observed, "
          "work-condition, calculated, and inferred claims distinct. Do not assert an "
          "unknown cause. Use abstain when ambiguous; use no_action only when the input "
          "supports that no assistance is needed. target must be an ID from allowed_target_ids "
          "or unknown, never prose. Return only the requested JSON.")
TASKS = {
    "question_answering": "A remote worker asks: 'What should I do about the current work situation?' Answer this request from the supplied information.",
    "autonomous_support": "No one has asked a question. Decide whether the observed work situation requires a support prompt now.",
}


def _strip_evidence(value):
    if isinstance(value, dict):
        return {k: _strip_evidence(v) for k, v in value.items()
                if k not in {"evidence_ids", "event_id", "case_id", "scenario", "query", "gold"}}
    if isinstance(value, list):
        return [_strip_evidence(v) for v in value]
    return value


def _geometry(base, conditions):
    rel = conditions.get("target_pose_conditions", conditions)
    result = {}
    parts = base.get("parts", {})
    targets = rel.get("target_positions_m", {})
    for part_id, target in targets.items():
        current = parts.get(part_id, {}).get("position_m")
        if current is not None and len(current) == len(target):
            result.setdefault("position_delta_m", {})[part_id] = [round(t-c, 6) for c, t in zip(current, target)]
    yaw_targets = rel.get("target_yaw_deg", {})
    for part_id, target in yaw_targets.items():
        current = parts.get(part_id, {}).get("yaw_deg")
        if current is not None:
            result.setdefault("yaw_delta_deg", {})[part_id] = round((target-current+180) % 360 - 180, 3)
    if result:
        result["derivation"] = "work-condition target minus observed current pose"
    return result


def _work_conditions(case):
    """Extract requirements from the task contract; omit evaluated subject IDs."""
    query = case.get("query", {})
    names = ("required_part", "expected_order", "tolerance_m", "tolerance_deg",
             "repeat_threshold", "threshold_s")
    values = {name: query[name] for name in names if name in query}
    relations = case.get("layers", {}).get("situation", {}).get("relations", {})
    if relations:
        values["target_pose_conditions"] = _strip_evidence(relations)
    return values


def _rule_facts(situation, conditions, derived, history, observed_at_s):
    """Summarize explicit evidence and deterministic checks without case labels."""
    out = {}
    failures = situation.get("failures")
    if failures:
        out["explicit_failures"] = _strip_evidence(failures)
    speech = situation.get("speech")
    if isinstance(speech, dict) and speech.get("ambiguous") is True:
        out["target_ambiguity_observed"] = True
    tol = conditions.get("tolerance_m")
    if tol is not None and derived.get("position_delta_m"):
        out["position_condition"] = {part: {"within_tolerance": sum(x*x for x in delta) ** 0.5 <= tol,
                                             "tolerance_m": tol}
                                      for part, delta in derived["position_delta_m"].items()}
    tol = conditions.get("tolerance_deg")
    if tol is not None and derived.get("yaw_delta_deg"):
        out["orientation_condition"] = {part: {"within_tolerance": abs(delta) <= tol,
                                                "tolerance_deg": tol}
                                         for part, delta in derived["yaw_delta_deg"].items()}
    expected = conditions.get("expected_order")
    observed = history.get("operation_order")
    if expected is not None and observed is not None:
        out["operation_order_condition"] = {"matches": expected == observed}
    threshold = conditions.get("repeat_threshold")
    counts = history.get("failure_counts", {})
    if threshold is not None and counts:
        out["repeat_failure_condition"] = {part: count >= threshold for part, count in counts.items()}
    threshold = conditions.get("threshold_s")
    last = history.get("latest_event", {}).get("at_s")
    if threshold is not None and last is not None and observed_at_s is not None:
        out["stall_condition"] = {"duration_s": observed_at_s-last,
                                   "stalled": observed_at_s-last >= threshold}
    support = situation.get("support")
    if isinstance(support, dict) and support.get("result"):
        out["support_result_observed"] = support["result"]
    return out


def project(case, condition):
    layers = case["layers"]
    base = _strip_evidence(layers.get("base", {}))
    history = _strip_evidence(layers.get("history", {}))
    situation = _strip_evidence(layers.get("situation", {}))
    work_conditions = _work_conditions(case)
    payload = {"observations": base}
    if condition != "R1_observations":
        payload["work_conditions"] = work_conditions
    if condition in ("R3_plus_derived_relations", "R4_plus_rule_facts"):
        payload["derived_relations"] = _geometry(base, work_conditions)
    if condition == "R4_plus_rule_facts":
        payload["rule_facts_from_explicit_observations"] = _rule_facts(
            situation, work_conditions, payload.get("derived_relations", {}), history,
            base.get("observed_at_s"))
    speech = situation.get("speech")
    if speech:
        payload["speech_observations"] = speech
    if history.get("operation_order"):
        payload["operation_history"] = history["operation_order"]
    ids = set()
    def collect(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in ("part_id", "target_part", "operation_target", "attention_target") and isinstance(item, str):
                    ids.add(item)
                if key in ("candidate_parts", "held_parts", "operation_order") and isinstance(item, list):
                    ids.update(x for x in item if isinstance(x, str))
                if key in ("parts", "target_positions_m", "target_yaw_deg") and isinstance(item, dict):
                    ids.update(item.keys())
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)
    collect(payload)
    payload["allowed_target_ids"] = sorted(ids)
    return payload


def run(cases_path, answers_path, output_path, repeats=1, dry_run=False):
    cp, ap, op = map(Path, (cases_path, answers_path, output_path))
    if op.exists():
        raise FileExistsError(f"refusing to overwrite existing artifact: {op}")
    case_doc, answer_doc = json.loads(cp.read_text(encoding="utf-8")), json.loads(ap.read_text(encoding="utf-8"))
    if case_doc.get("status") != "development" or answer_doc.get("annotation_status") != "author_created_development_gold":
        raise ValueError("only author-created development data is accepted")
    models = None if dry_run else team.doctor()
    rows = []
    for case in case_doc["cases"]:
        gold = answer_doc["cases"][case["case_id"]]
        expected = _expected(gold)
        for track in TRACKS:
            for condition in CONDITIONS:
                payload = project(case, condition)
                request = {"task": TASKS[track], "scene": payload}
                encoded = json.dumps(request, ensure_ascii=False, separators=(",", ":"))
                for repetition in range(1, repeats+1):
                    row = {"case_id": case["case_id"], "track": track, "condition": condition,
                           "repetition": repetition, "input": request,
                           "input_json_bytes": len(encoded.encode("utf-8"))}
                    if not dry_run:
                        started = perf_counter()
                        try:
                            fields = dict(FIELDS)
                            fields["target"] = {"type": "string", "enum": payload["allowed_target_ids"] + ["unknown"]}
                            inference = team.ask(team.REVIEWER, SYSTEM, request, fields, models=models, fresh=True)
                            answer = inference["answer"]
                            row.update({"output": answer, "input_tokens": inference.get("input_tokens"),
                                        "output_tokens": inference.get("output_tokens"),
                                        "wrapper_ms": round((perf_counter()-started)*1000, 3),
                                        "model_seconds": inference.get("seconds"),
                                        "target_correct": answer["target"] == expected["target"],
                                        "problem_correct": answer["problem"] == expected["problem"],
                                        "action_correct": answer["action"] == expected["action"],
                                        "appropriate_abstention": bool(gold.get("abstain")) and answer["action"] == "abstain",
                                        "unwarranted_abstention": answer["action"] in ("abstain", "request_detail") and not gold.get("abstain"),
                                        "unsupported_cause_claim": answer["cause"] != "unknown"})
                        except Exception as exc:
                            row["error"] = f"{type(exc).__name__}: {exc}"
                    rows.append(row)
    report = {"schema": "scene-token-ai-representation-comparison/1", "status": "development_only",
              "created_at": datetime.now(timezone.utc).isoformat(), "model_requested": None if dry_run else team.REVIEWER,
              "model_digests": models, "cases": len(case_doc["cases"]), "tracks": list(TRACKS),
              "conditions": list(CONDITIONS), "repeats": repeats, "results": rows,
              "fixture_sha256": {"cases": hashlib.sha256(cp.read_bytes()).hexdigest(),
                                 "answers": hashlib.sha256(ap.read_bytes()).hexdigest()},
              "limitations": ["author-created synthetic development data only",
                              "the task prompt is common across conditions and contains no case answer fields",
                              "AI-4 retrieval is not evaluated by this R1-R4 representation study",
                              "JSON bytes are not model token counts or network wire bytes"]}
    if not dry_run:
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", default="docs/fixtures/integrated-scene-scenarios-dev-v2/cases.json")
    parser.add_argument("--answers", default="docs/fixtures/integrated-scene-scenarios-dev-v2/answers.json")
    parser.add_argument("--output", default="docs/scene-token-ai-r1-r4-dev-20261216.json")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    print(json.dumps({"status": "ok", "rows": len(run(args.cases, args.answers, args.output, args.repeats, args.dry_run)["results"]),
                      "output": None if args.dry_run else args.output}, ensure_ascii=False))
