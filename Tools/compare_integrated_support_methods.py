"""Compare local Qwen and rule candidates from the same integrated-token fact."""
import argparse
import hashlib
import json
import time
from pathlib import Path

import pc_live_context
import local_agent_team
from scene_token_integrated import validate_integrated
from scene_token_integrated_receiver import candidate_for_fact, process


def run(token_path, output_path):
    token_path, output_path = Path(token_path), Path(output_path)
    if output_path.exists():
        raise ValueError("Refusing to overwrite an existing report")
    token = json.loads(token_path.read_text(encoding="utf-8"))
    validate_integrated(token)
    receiver = process(token)
    fact = receiver["interpretation"]["fact"]
    models = local_agent_team.doctor()
    start = time.perf_counter_ns()
    try:
        trace = pc_live_context.compose_with_trace(fact) if fact else {
            "text": None, "raw_text": None, "accepted": False,
            "reason": "no_grounded_fact"}
        elapsed_ms = (time.perf_counter_ns() - start) / 1e6
        qwen = {"status": "candidate" if trace["accepted"] else "abstained",
                "text": trace["text"], "raw_text": trace.get("raw_text"),
                "rejection_reason": trace.get("reason"),
                "evidence_ids": fact.get("evidence", []) if fact else [],
                "approval_required": True}
    except Exception as exc:
        elapsed_ms = (time.perf_counter_ns() - start) / 1e6
        qwen = {"status": "error", "error": type(exc).__name__,
                "evidence_ids": fact.get("evidence", []) if fact else [],
                "approval_required": True}
    report = {"schema": "integrated-support-method-comparison/1",
              "input_sha256": hashlib.sha256(token_path.read_bytes()).hexdigest(),
              "input_schema": token["schema"],
              "input_basis": "same integrated-token-only fact for both methods",
              "fact": fact,
              "models_present": models,
              "rule_based": candidate_for_fact(fact),
              "local_qwen3": {**qwen, "model_requested": local_agent_team.REVIEWER,
                              "model_digest": models[local_agent_team.REVIEWER],
                              "elapsed_ms": elapsed_ms},
              "scoring_note": "Synthetic development case; outputs require expert review; no efficacy claim."}
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("token")
    parser.add_argument("output")
    args = parser.parse_args()
    result = run(args.token, args.output)
    print(json.dumps({"rule": result["rule_based"], "qwen": result["local_qwen3"]},
                     ensure_ascii=False, indent=2))
