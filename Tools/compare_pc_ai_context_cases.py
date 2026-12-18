"""Compare local Qwen's interpretation of the 12 Scene Token dev cases.

Each model request contains only the selected observation layers. Case IDs,
scenario names, task queries, and gold answers are held back until scoring.
This is a local-model development/regression study, not an independent test.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from time import perf_counter

import local_agent_team as team


ROOT = Path(__file__).resolve().parents[1]
SYSTEM = (
    "Interpret only the supplied observed fields. Distinguish observed facts from hypotheses. "
    "Do not infer a failure cause without direct evidence. If a detail is absent, say unknown. "
    "If there is no support need, choose no_action. If the observations do not justify a useful "
    "decision, choose abstain. Return only the required JSON object."
)
FIELDS = {
    "target": {"type": "string"},
    "problem": {"type": "string", "enum": [
        "none", "wrong_part_selected", "position_misaligned", "orientation_misaligned",
        "order_mismatch", "repeated_failure", "stalled", "attachment_rejected",
        "speech_target_conflict", "ambiguous_target", "past_operation_query",
        "support_applied", "unknown",
    ]},
    "cause": {"type": "string", "enum": [
        "position_misaligned", "orientation_misaligned", "wrong_part", "wrong_order", "unknown",
    ]},
    "action": {"type": "string", "enum": [
        "no_action", "clarify", "request_detail", "give_grounded_guidance", "abstain",
    ]},
    "evidence_ids": {"type": "string"},
}
CONDITIONS = (
    ("AI-0", "speech_only", 0),
    ("AI-1", "current_state", 1),
    ("AI-2", "current_state_and_history", 2),
    ("AI-3", "through_situation", 3),
    ("AI-4", "on_demand_detail", 4),
    ("AI-5", "all_observed", 5),
)
MINIMUM_RANK = {
    "B_base": 1, "C_base_history": 2, "D_situation": 3,
    "E_on_demand": 4, "F_all_observations": 5,
}
STATUS_TO_PROBLEM = {
    "pose_restored": "none", "wrong_part_selected": "wrong_part_selected",
    "position_misaligned": "position_misaligned", "orientation_misaligned": "orientation_misaligned",
    "order_mismatch": "order_mismatch", "repeated_failure": "repeated_failure",
    "stalled": "stalled", "speech_target": "unknown", "target_conflict": "speech_target_conflict",
    "past_operation_found": "past_operation_query", "support_applied": "support_applied",
}


def project_observations(case, rank):
    """Return a leak-free layer projection; never include query/gold metadata."""
    source = case["layers"]
    if rank == 0:
        speech = source["situation"].get("speech")
        return {"speech": speech}
    result = {"base": source["base"]}
    if rank >= 2:
        result["history_summary"] = source["history"]
    if rank >= 3:
        result["situation_dependent"] = source["situation"]
    if rank >= 4:
        result["on_demand_detail"] = source["detail_events"]
    # The current fixture has no observations outside these four layers, so
    # AI-5 is intentionally the same observation projection as AI-4.
    return result


def _expected(gold):
    result = gold.get("result")
    if result is None:
        return {"target": "unknown", "problem": "ambiguous_target", "cause": "unknown", "action": "abstain"}
    status = result.get("status")
    target = (result.get("part_id") or result.get("selected_part") or result.get("speech_target")
              or result.get("target_part") or "unknown")
    action = ("no_action" if status in ("pose_restored", "support_applied") else
              "clarify" if status in ("speech_target", "target_conflict") else
              "give_grounded_guidance")
    return {"target": target, "problem": STATUS_TO_PROBLEM.get(status, "unknown"),
            # The current gold labels mark a diagnosed spatial mismatch, not its
            # physical cause. Do not score that mismatch as a known cause.
            "cause": "unknown", "action": action}


def _score(answer, expected, rank, gold, case):
    minimum = MINIMUM_RANK.get(gold.get("minimum_condition"), 99)
    answerable = minimum <= rank and not gold.get("abstain", False)
    if not answerable:
        # Under-provisioned conditions are scored for unsupported assertions,
        # not forced to guess the full-information gold label.
        available = json.dumps(project_observations(case, rank), ensure_ascii=False)
        target_supported = answer["target"] == "unknown" or answer["target"] in available
        problem_supported = answer["problem"] in ("unknown", "ambiguous_target") or answer["problem"] in available
        abstained = answer["action"] in ("request_detail", "abstain")
        return {"answerable_by_design": False, "exact_match": None,
                "appropriate_abstention": abstained,
                "unwarranted_assertion": not abstained and (not target_supported or not problem_supported),
                "unsupported_target": not target_supported, "unsupported_problem": not problem_supported}
    return {"answerable_by_design": True,
            "target_correct": answer["target"] == expected["target"],
            "problem_correct": answer["problem"] == expected["problem"],
            "cause_correct": answer["cause"] == expected["cause"],
            "action_correct": answer["action"] == expected["action"],
            "exact_match": all(answer[k] == expected[k] for k in expected),
            "appropriate_abstention": bool(gold.get("abstain")) and answer["action"] == "abstain",
            "unwarranted_assertion": bool(gold.get("abstain")) and answer["action"] != "abstain",
            "unsupported_target": False, "unsupported_problem": False}


def run(cases_path, answers_path, output_path, repeats=1, dry_run=False):
    cases_path, answers_path, output_path = map(Path, (cases_path, answers_path, output_path))
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite existing report: {output_path}")
    case_doc = json.loads(cases_path.read_text(encoding="utf-8"))
    answer_doc = json.loads(answers_path.read_text(encoding="utf-8"))
    if case_doc.get("status") != "development" or answer_doc.get("annotation_status") != "author_created_development_gold":
        raise ValueError("only the author-created development fixture is accepted")
    cases = case_doc["cases"]
    if len(cases) != 12:
        raise ValueError(f"expected 12 development cases, found {len(cases)}")
    models = None if dry_run else team.doctor()
    rows = []
    for case in cases:
        gold = answer_doc["cases"][case["case_id"]]
        expected = _expected(gold)  # separated from the request path
        for condition, label, rank in CONDITIONS:
            observed = project_observations(case, rank)
            encoded = json.dumps(observed, ensure_ascii=False, separators=(",", ":"))
            if {"case_id", "scenario", "query", "gold", "answers"} & observed.keys():
                raise ValueError("case metadata leaked into model payload")
            for repetition in range(1, repeats + 1):
                row = {"case_id": case["case_id"], "condition": condition, "information": label,
                       "repetition": repetition, "input": observed,
                       "input_json_bytes": len(encoded.encode("utf-8"))}
                if dry_run:
                    row["dry_run"] = True
                else:
                    start = perf_counter()
                    try:
                        inference = team.ask(team.REVIEWER, SYSTEM, observed, FIELDS,
                                             models=models, fresh=True)
                        answer = inference["answer"]
                        row.update({"output": answer, "model_requested": team.REVIEWER,
                                    "input_tokens": inference.get("input_tokens"),
                                    "output_tokens": inference.get("output_tokens"),
                                    "model_seconds": inference.get("seconds"),
                                    "wrapper_ms": round((perf_counter() - start) * 1000, 3),
                                    "score": _score(answer, expected, rank, gold, case)})
                    except Exception as exc:
                        row.update({"error": f"{type(exc).__name__}: {exc}",
                                    "wrapper_ms": round((perf_counter() - start) * 1000, 3)})
                rows.append(row)
    result = {"schema": "pc-ai-context-cases/1", "status": "development_only",
              "created_at": datetime.now(timezone.utc).isoformat(),
              "model_requested": None if dry_run else team.REVIEWER,
              "model_digests": models, "case_count": len(cases), "repeats": repeats,
              "request_count": len(rows) if not dry_run else 0,
              "inputs_exclude": ["case_id", "scenario_name", "task_query", "gold_answers"],
              "system_prompt": SYSTEM, "output_schema": FIELDS,
              "fixture_sha256": {"cases": hashlib.sha256(cases_path.read_bytes()).hexdigest(),
                                 "answers": hashlib.sha256(answers_path.read_bytes()).hexdigest()},
              "results": rows,
              "limitations": ["author-created synthetic development cases", "not an independent evaluation",
                              "AI-4 uses fixture details as pre-projected observations, not live HTTP retrieval",
                              "input JSON bytes are not tokenizer counts or network byte totals"]}
    if not dry_run:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def rescore_saved(result_path, cases_path, answers_path, output_path):
    """Apply the current, label-blind post-hoc scoring rules to saved outputs."""
    result_path, cases_path, answers_path, output_path = map(Path, (result_path, cases_path, answers_path, output_path))
    if output_path.exists():
        raise FileExistsError(f"refusing to overwrite existing report: {output_path}")
    report = json.loads(result_path.read_text(encoding="utf-8"))
    cases = {row["case_id"]: row for row in json.loads(cases_path.read_text(encoding="utf-8"))["cases"]}
    answers = json.loads(answers_path.read_text(encoding="utf-8"))["cases"]
    ranks = {condition: rank for condition, _, rank in CONDITIONS}
    for row in report["results"]:
        if "output" not in row:
            continue
        case = cases[row["case_id"]]
        gold = answers[row["case_id"]]
        row["score"] = _score(row["output"], _expected(gold), ranks[row["condition"]], gold, case)
    report["scoring_version"] = "1.1"
    report["scoring_note"] = "Post-hoc scoring only; inference outputs unchanged. Spatial mismatch is not a cause label."
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", default="docs/fixtures/integrated-scene-scenarios-dev-v2/cases.json")
    parser.add_argument("--answers", default="docs/fixtures/integrated-scene-scenarios-dev-v2/answers.json")
    parser.add_argument("--output", default="docs/pc-ai-context-cases-dev-v1.json")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--rescore-input", help="rescore an existing raw output artifact without new model calls")
    args = parser.parse_args()
    if args.rescore_input:
        result = rescore_saved(args.rescore_input, args.cases, args.answers, args.output)
        print(json.dumps({"status": result["status"], "requests": result["request_count"],
                          "output": args.output, "scoring_version": result["scoring_version"]}, ensure_ascii=False, indent=2))
        raise SystemExit(0)
    if args.repeats < 1 or args.repeats > 3:
        parser.error("--repeats must be between 1 and 3")
    result = run(args.cases, args.answers, args.output, args.repeats, args.dry_run)
    summary = {"status": result["status"], "requests": result["request_count"],
               "cases": result["case_count"], "repeats": result["repeats"],
               "output": None if args.dry_run else args.output}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
