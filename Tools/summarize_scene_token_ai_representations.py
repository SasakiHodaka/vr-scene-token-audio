"""Summarize an R1-R4 local AI development run without changing its rows."""
import json
import statistics
from pathlib import Path
import argparse


def summarize(path):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    result = {"schema": "scene-token-ai-representation-summary/1", "status": doc["status"],
              "model_requested": doc["model_requested"], "conditions": {}}
    for track in doc["tracks"]:
        for condition in doc["conditions"]:
            rows = [r for r in doc["results"] if r["track"] == track and r["condition"] == condition]
            ok = [r for r in rows if "output" in r]
            result["conditions"][f"{track}/{condition}"] = {
                "n": len(rows), "successful_calls": len(ok),
                "target_correct": sum(bool(r.get("target_correct")) for r in ok),
                "problem_correct": sum(bool(r.get("problem_correct")) for r in ok),
                "action_correct": sum(bool(r.get("action_correct")) for r in ok),
                "appropriate_abstention": sum(bool(r.get("appropriate_abstention")) for r in ok),
                "unwarranted_abstention": sum(bool(r.get("unwarranted_abstention")) for r in ok),
                "unsupported_cause_claim": sum(bool(r.get("unsupported_cause_claim")) for r in ok),
                "unsupported_evidence_claim": sum(r.get("output", {}).get("evidence_ids") not in (None, "", "n/a", "unknown") for r in ok),
                "no_action_conflicts_with_rule": sum(
                    r.get("output", {}).get("action") == "no_action" and any(
                        check.get("within_tolerance") is False
                        for key in ("position_condition", "orientation_condition")
                        for check in (r.get("input", {}).get("scene", {}).get("rule_facts_from_explicit_observations", {}).get(key, {}).values())
                        if isinstance(check, dict))
                    for r in ok),
                "mean_input_json_bytes": round(statistics.mean(r["input_json_bytes"] for r in rows), 1) if rows else None,
                "mean_input_tokens": round(statistics.mean(r["input_tokens"] for r in ok if r.get("input_tokens") is not None), 1) if any(r.get("input_tokens") is not None for r in ok) else None,
                "median_wrapper_ms": round(statistics.median(r["wrapper_ms"] for r in ok if r.get("wrapper_ms") is not None), 1) if ok else None,
            }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input")
    parser.add_argument("--output")
    args = parser.parse_args()
    text = json.dumps(summarize(args.input), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    print(text, end="")
