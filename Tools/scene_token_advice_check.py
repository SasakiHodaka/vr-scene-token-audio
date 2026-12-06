"""Check applicability of an expert's prerequisite-completion advice."""
import argparse
import json
from pathlib import Path

from unity_observation_pipeline import Receiver, deliver, encode, load_json


def check_advice(receiver, work_definition):
    """Evaluate one advice type against an explicitly mapped workflow edge."""
    catalog = work_definition["catalog_version"]
    addressed = work_definition["addressed_process_id"]
    prerequisite = work_definition["prerequisite_process_id"]
    relation_id = work_definition["requires_relation_id"]
    relation = receiver.snapshot["relations"].get(relation_id)
    state = receiver.query({
        "kind": "state", "domain": "process", "entity": prerequisite, "field": "state",
    })
    relation_evidence = relation["evidence_id"] if relation else None
    result = {
        "decision": "hold",
        "reason": "workflow_mapping_unconfirmed",
        "session_id": receiver.meta["session_id"],
        "at_s": receiver.at,
        "work_definition": work_definition,
        "relation_id": relation_id,
        "relation_evidence_id": relation_evidence,
        "process_state": state["value"],
        "process_state_status": state["status"],
        "process_state_evidence_ids": state["evidence_ids"],
    }
    if receiver.meta["catalog_version"] != catalog:
        return result
    if state["status"] == "unavailable":
        return dict(result, reason=state["reason"])
    if not relation or relation["retracted"] or (
        relation["kind"], relation["source"], relation["target"]
    ) != ("requires", addressed, prerequisite):
        return result
    expires = relation["valid_until_s"]
    if relation_evidence not in receiver.evidence or (expires is not None and receiver.at >= expires):
        return dict(result, reason="workflow_evidence_unavailable")
    if state["status"] != "known" or not state["trace_complete"]:
        return dict(result, reason="confirm_process_state")
    if state["value"] == "completed":
        return dict(result, decision="stop", reason="prerequisite_already_completed")
    if state["value"] in ("not_started", "started"):
        return dict(result, decision="applicable", reason="prerequisite_incomplete")
    return dict(result, reason="confirm_process_state")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("token", type=Path)
    parser.add_argument("work_definition", type=Path)
    args = parser.parse_args()
    packet = load_json(args.token.read_bytes())
    if "delivery" not in packet:
        packet = deliver(packet, "F", len(packet["tokens"]) - 1)
    verdict = check_advice(Receiver(encode(packet)), load_json(args.work_definition.read_bytes()))
    print(json.dumps(verdict, indent=2))


if __name__ == "__main__":
    main()
