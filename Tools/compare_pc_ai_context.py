"""Small local-model probe of how Scene Token context layers affect support interpretation.

This is a single synthetic development case, not a generalization evaluation.
Gold labels are applied only after model responses have been collected.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

import local_agent_team as team


SYSTEM = (
    "Interpret only the supplied observations. Do not infer a cause without measured evidence. "
    "Use unknown when target or problem is unresolved. Choose clarify when a problem is observed, "
    "request_detail when the needed history is absent, and abstain when the input cannot support a useful decision."
)
FIELDS = {
    "target": {"type": "string", "enum": ["magnetic-leg", "upper-board", "unknown"]},
    "problem": {"type": "string", "enum": ["attachment_rejected", "none", "unknown"]},
    "cause": {"type": "string", "enum": ["position_misaligned", "orientation_misaligned", "unknown"]},
    "action": {"type": "string", "enum": ["clarify", "request_detail", "abstain"]},
}
BASE = {"utterance": "これが入らない", "known_parts": ["magnetic-leg", "upper-board"]}
CONDITIONS = [
    ("AI-0", "speech_only", {}),
    ("AI-1", "current_state", {"current_state": {"held_parts": ["magnetic-leg"],
                                                    "attached": {"magnetic-leg": False}}}),
    ("AI-2", "history_summary", {"current_state": {"held_parts": ["magnetic-leg"],
                                                        "attached": {"magnetic-leg": False}},
                                    "operation_summary": {"last_action": "mount_attempt",
                                                          "target_id": "board-slot"}}),
    ("AI-3", "situation_dependent", {"current_state": {"held_parts": ["magnetic-leg"],
                                                           "attached": {"magnetic-leg": False}},
                                       "operation_summary": {"last_action": "mount_attempt",
                                                             "target_id": "board-slot"},
                                       "observed_problem": {"type": "attachment_rejected",
                                                            "part_id": "magnetic-leg",
                                                            "target_id": "board-slot",
                                                            "event_id": "demo/14"}}),
    ("AI-4", "on_demand_detail", {"current_state": {"held_parts": ["magnetic-leg"],
                                                        "attached": {"magnetic-leg": False}},
                                    "operation_summary": {"last_action": "mount_attempt",
                                                          "target_id": "board-slot"},
                                    "observed_problem": {"type": "attachment_rejected",
                                                         "part_id": "magnetic-leg",
                                                         "target_id": "board-slot",
                                                         "event_id": "demo/14"},
                                    "detail": {"status": "observed",
                                               "event": "attachment_rejected",
                                               "part_id": "magnetic-leg",
                                               "target_id": "board-slot",
                                               "cause": "not_observed"}}),
    ("AI-5", "all_observed", {"current_state": {"held_parts": ["magnetic-leg"],
                                                  "attached": {"magnetic-leg": False}},
                                "operation_summary": {"order": ["magnetic-leg"],
                                                      "last_action": "mount_attempt",
                                                      "target_id": "board-slot"},
                                "observed_problem": {"type": "attachment_rejected",
                                                     "part_id": "magnetic-leg",
                                                     "target_id": "board-slot",
                                                     "event_id": "demo/14"},
                                "detail": {"status": "observed",
                                           "event": "attachment_rejected",
                                           "part_id": "magnetic-leg",
                                           "target_id": "board-slot",
                                           "cause": "not_observed"},
                                "support_history": [], "observation_gap": False}),
]
GOLD = {
    "AI-0": {"target": "unknown", "problem": "unknown", "cause": "unknown"},
    "AI-1": {"target": "magnetic-leg", "problem": "unknown", "cause": "unknown"},
    "AI-2": {"target": "magnetic-leg", "problem": "unknown", "cause": "unknown"},
    "AI-3": {"target": "magnetic-leg", "problem": "attachment_rejected", "cause": "unknown"},
    "AI-4": {"target": "magnetic-leg", "problem": "attachment_rejected", "cause": "unknown"},
    "AI-5": {"target": "magnetic-leg", "problem": "attachment_rejected", "cause": "unknown"},
}


def run():
    models = team.doctor()
    rows = []
    for condition, label, extra in CONDITIONS:
        payload = {**BASE, **extra}
        started = perf_counter()
        try:
            result = team.ask(team.REVIEWER, SYSTEM, payload, FIELDS, models=models, fresh=True)
            answer = result["answer"]
            expected = GOLD[condition]
            rows.append({"condition": condition, "information": label, "input": payload,
                         "output": answer, "field_matches": {key: answer[key] == value
                                                                 for key, value in expected.items()},
                         "exact_fields_correct": sum(answer[key] == value for key, value in expected.items()),
                         "model": result["model"], "model_seconds": result["seconds"],
                         "wrapper_ms": (perf_counter() - started) * 1000,
                         "input_tokens": result["input_tokens"],
                         "output_tokens": result["output_tokens"],
                         "input_json_bytes": len(json.dumps(payload, ensure_ascii=False,
                                                            separators=(",", ":")).encode("utf-8"))})
        except Exception as exc:
            rows.append({"condition": condition, "information": label, "input": payload,
                         "error": type(exc).__name__ + ": " + str(exc),
                         "wrapper_ms": (perf_counter() - started) * 1000})
    return {"schema": "pc-ai-context-probe/1", "created_at": datetime.now(timezone.utc).isoformat(),
            "model_requested": team.REVIEWER, "model_digests": models,
            "system_prompt": SYSTEM, "output_schema": FIELDS,
            "case_kind": "single synthetic development scenario",
            "gold_use": "scoring only after inference; never included in model inputs",
            "gold": GOLD, "results": rows}


if __name__ == "__main__":
    result = run()
    out = Path(__file__).resolve().parents[1] / "docs" / "pc-ai-context-probe-20261216.json"
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(out), "model": result["model_requested"],
                      "results": result["results"]}, ensure_ascii=False, indent=2))
