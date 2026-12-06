"""Inspect observed work state, separate shared declarations and candidate inferences."""

import argparse
from pathlib import Path

from run_unity_representation_comparison import purpose_fields
from scene_token_composition_view import project
from scene_token_question_knowledge import knowledge_stamp, validate_knowledge
from scene_token_question_projection import project_questions
from scene_token_work_forecast import forecast
from unity_observation_pipeline import Receiver, deliver, encode, load_json, produce, read_observations


def project_world_request(packet, at, query):
    delivery = deliver(packet, "F", at)
    fields = {"work", "relations"} if query["kind"] == "next_phases" else purpose_fields(query)
    selected = project(delivery, fields)
    receiver = Receiver(encode(selected))
    if query["kind"] == "next_phases":
        response = {"source": "rule_candidate", **forecast(receiver)}
    else:
        response = receiver.query(query)
        if response["status"] == "known" and not response["trace_complete"]:
            response = {**response, "status": "unavailable", "reason": "required_observation_missing", "value": None}
    return {"at_s": at, "query": query, "selected_fields": sorted(fields),
            "full_bytes": len(encode(delivery)), "projected_bytes": len(encode(selected)),
            "answer": response}


def describe_world(packet, at, *, knowledge=None):
    receiver = Receiver.from_packet(deliver(packet, "F", at))
    snapshot = receiver.snapshot
    events = [event for frame in receiver.tokens for event in frame["events"]]
    # A declaration of operational prerequisites controls what the forecast may claim.
    # Aliases and mounting knowledge are separate and cannot assert an observation.
    shared = {"workflow_version": snapshot["catalog_version"], "workflow_complete": snapshot["catalog_complete"],
              "workflow_basis": receiver.meta["catalog_basis"]}
    if knowledge is not None:
        shared.update(stamp=knowledge_stamp(validate_knowledge(knowledge)), parts=knowledge["parts"])
    questions = project_questions(events, knowledge=knowledge) if receiver.ready else []
    return {
        "session_id": receiver.meta["session_id"], "clock_id": receiver.meta["clock_id"], "at_s": at,
        "observations": {
            "status": "available" if receiver.ready else "observation_gap",
            "last_observed_state": snapshot["state_end"], "last_observed_relations": snapshot["relations"],
            "operation_history": [event for event in events if event["kind"] == "operation"],
            "evidence": snapshot["evidence"],
        },
        "shared_knowledge": shared,
        "candidates": {"next_phases": forecast(receiver), "questions": questions},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("observations", "config", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--knowledge", type=Path)
    parser.add_argument("--at", type=int)
    parser.add_argument("--requests", type=Path, help="Optional JSON list of time-scoped receiver queries")
    args = parser.parse_args()
    records = read_observations(args.observations)
    packet = produce(records, load_json(args.config.read_bytes()))
    knowledge = load_json(args.knowledge.read_bytes()) if args.knowledge is not None else None
    report = describe_world(packet, args.at if args.at is not None else len(packet["tokens"]) - 1, knowledge=knowledge)
    if args.requests:
        report["receiver_requests"] = [project_world_request(packet, item["at_s"], item["query"])
                                       for item in load_json(args.requests.read_bytes())]
    with args.output.open("xb") as stream:
        stream.write(encode(report))


if __name__ == "__main__":
    main()
