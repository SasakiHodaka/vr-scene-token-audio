"""Standalone JSON-lines receiver for integrated Scene Tokens.

The process accepts only scene-token-integrated/1 on stdin. It has no sender
snapshot, event archive, or evaluation-label input.
"""
import json
import sys

from pc_live_context import rule
from scene_token_integrated import restore_integrated_view, validate_integrated
from scene_token_interpreter import interpret_scene_token


def candidate_for_fact(fact):
    """Generate the same deterministic candidate from any source fact view."""
    if fact is None:
        return {"status": "needs_more_information",
                "text": "共有情報から支援対象を特定できません。熟練者に確認してください。",
                "evidence_ids": [], "specificity_level": 0}
    if fact.get("count") and not fact.get("detail_available"):
        return {"status": "needs_more_information",
                "text": "必要な操作回数が共有情報に含まれていません。追加取得するか熟練者に確認してください。",
                "evidence_ids": fact.get("evidence", []), "specificity_level": 0}
    if fact.get("related_failure"):
        failure = fact["related_failure"]
        return {"status": "candidate",
                "text": (f"{failure['part']}の{failure.get('target_id') or '取付先'}への取付拒否が記録されています。"
                         "向きと位置のどちらを確認しますか？"),
                "evidence_ids": fact.get("evidence", []), "specificity_level": 2}
    return {"status": "candidate", "text": rule(fact),
            "evidence_ids": fact.get("evidence", []), "specificity_level": 1}


def process(token):
    validate_integrated(token)
    restored = restore_integrated_view(token)
    interpretation = interpret_scene_token(token)
    candidate = interpretation["support_candidate"]
    return {"schema": "scene-token-integrated-receiver-result/1",
            "session_id": token["identity"]["session_id"],
            "sequence": token["identity"]["sequence"],
            "restored": restored,
            "interpretation": interpretation,
            "support_candidate": candidate,
            "detail_request": interpretation.get("detail_request"),
            "approval_required": True}


def main():
    for raw_line in sys.stdin.buffer:
        try:
            token = json.loads(raw_line.decode("utf-8"))
            result = process(token)
        except (ValueError, TypeError, KeyError, AttributeError, json.JSONDecodeError) as exc:
            result = {"schema": "scene-token-integrated-receiver-result/1",
                      "error": str(exc)}
        print(json.dumps(result, ensure_ascii=True, separators=(",", ":"), allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
