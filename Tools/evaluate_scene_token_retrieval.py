"""Independent, causal Groq evaluation for history retrieval on a frozen holdout."""

import argparse
from hashlib import sha256
from math import ceil
import os
from pathlib import Path
from time import perf_counter_ns

from compare_scene_token_history_retrieval import scope_relation, world_roots
from evaluate_scene_token_semantics import evaluate
from scene_token_composition_view import project
from scene_token_model_http import GROQ_MODEL, GROQ_URL, provider_options, request_json
from scene_token_projection_increment import extend
from scene_token_world_state import project_world_request
from unity_observation_pipeline import deliver, encode, load_json, produce, read_observations


def causal_inputs(records, request):
    speaker, utterance = request["speaker_id"], request["utterance_id"]
    speech = [row for row in records if row.get("actor_id") == speaker and row.get("utterance_id") == utterance]
    end, = (row for row in speech if row["kind"] == "speech" and row["action"] == "end")
    transcript, = (row for row in speech if row.get("action") == "speech_transcript" and row["known"])
    if transcript["sequence"] <= end["sequence"]:
        raise ValueError("Expected finalized speech followed by a transcript")
    if not any("\u3040" <= char <= "\u30ff" or "\u4e00" <= char <= "\u9fff"
               for char in transcript["evidence_note"]):
        raise ValueError("Expected a Japanese transcript; verify the source text encoding")
    prefix = [row for row in records if row["sequence"] <= end["sequence"]]
    gap = max((row["sequence"] for row in prefix if row["kind"] == "gap"), default=0)
    common = [row for row in speech if row["kind"] == "speech" and gap < row["sequence"] <= end["sequence"]]
    history = [row for row in prefix if row["sequence"] > gap and row not in common]
    return prefix, history, common, transcript, end


def select_history(history, request, mode, packet, at, end_time):
    query = request["query"]
    if mode == "fixed_time":
        return [row for row in history if row["observed_at_s"] >= end_time - 1]
    if mode == "fixed_count":
        return history[-2:]
    if mode == "unrestricted_archive":
        return history
    if mode == "object_index":
        return [row for row in history if request["object_scope"] in (row.get("object_id"), row.get("target_id"))]
    if mode == "operation_index":
        return [row for row in history if row["kind"] == "operation" and row["action"] in request["actions"]]
    if mode == "relation_index":
        # Join updates and retractions via the observed relation identifier.
        relations = {row["relation_id"] for row in history if row["kind"] == "relation"
                     and row.get("subject_id") == query["speech"]}
        return [row for row in history if row["kind"] == "relation" and row["relation_id"] in relations]
    if mode == "world_query":
        ids = world_roots(project_world_request(packet, at, query)["answer"])
        return [row for row in history if row["event_id"] in ids]
    raise ValueError(f"Unknown retrieval mode: {mode}")


def delivery_bytes(packet, at, common, selected):
    original = deliver(packet, "F", at)
    empty = project(original, set())

    def retain(ids):
        return {**empty, "tokens": [{**frame, "events": [e for e in source["events"] if e["event_id"] in ids]}
                                     for frame, source in zip(empty["tokens"], original["tokens"], strict=True)]}

    baseline_ids = {row["event_id"] for row in common}
    baseline = retain(baseline_ids)
    expanded = retain(baseline_ids | {row["event_id"] for row in selected})
    wire, restored = extend(baseline, expanded)
    if restored != expanded:
        raise ValueError("History increment did not restore the selected observations")
    return len(encode(baseline)), len(wire)


def run_case(records, config, request, label, mode, transport):
    prefix, history, common, transcript, end = causal_inputs(records, request)
    start = perf_counter_ns()
    packet = produce(prefix, config)
    at = ceil(end["observed_at_s"])
    selected = select_history(history, request, mode, packet, at, end["observed_at_s"])
    base_bytes, increment_bytes = delivery_bytes(packet, at, common, selected)
    snapshot = packet["tokens"][at]["snapshot"]
    scope = [scope_relation(event, snapshot, end["observed_at_s"], request["utterance_id"])
             for event in selected if event["kind"] == "relation"]
    elapsed = perf_counter_ns() - start
    records_for_model = sorted([*selected, *common, transcript], key=lambda event: event["sequence"])
    response_log = []

    def model(job):
        payload = {key: value for key, value in job.items() if key != "observations"}
        payload["scene_token"] = {"observations": job["observations"], "relation_scope": scope}
        payload["instruction"] += (" Relation scope describes the supplied observations at the speech boundary. "
                                   "A historical, expired, retracted, or another utterance's relation cannot "
                                   "ground the current utterance's target.")
        if "object_scope" in request:
            payload["declared_location_scope"] = request["object_scope"]
        reply = transport(payload, lambda metadata: response_log.append(
            {**metadata, "input": payload, "input_bytes": len(encode(payload))}))
        if isinstance(reply, dict) and isinstance(reply.get("evidence_ids"), list):
            rejected = {row["event_id"] for row in scope if row["relation_kind"] in {"refers_to", "refers_to_part"}
                        and not row["current_utterance_relation"]}
            if any(isinstance(root, str) and root in rejected for root in reply["evidence_ids"]):
                response_log[-1]["rejected_relation_citation"] = True
                response_log[-1]["rejected_model_output"] = reply
                raise ValueError("invalid_model_evidence")
        return reply

    condition = {"id": mode, "kinds": sorted({row["kind"] for row in records_for_model}),
                 "direct_context": True, "operation_history_intent": True}
    result = evaluate(records_for_model, [label], condition, model if transport is not None else None,
                      response_log=response_log)
    score, = result["scores"]
    groups = [set(group) for group in label.get("required_root_groups", [])]
    acquired = {event["event_id"] for event in [*prefix, transcript]}
    eligible = {event["event_id"] for event in [*history, *common, transcript]}
    supplied = {event["event_id"] for event in records_for_model}
    cited = set(score["evidence_ids"])
    calls = result["measured_model_calls"]
    judged = transport is None or any(call.get("response_model") for call in calls)
    stages = {
        "source": {"groups_present_in_capture": sum(bool(group & acquired) for group in groups),
                   "groups_after_gap_boundary": sum(bool(group & eligible) for group in groups),
                   "groups_required": len(groups)},
        "composition": {"groups_supplied": sum(bool(group & supplied) for group in groups),
                        "groups_visible_to_judge": score["available_annotated_root_groups"]},
        "interpretation": {"measured": judged, "intent_matches": score["intent_matches"] if judged else None,
                           "target_outcome": score["target_outcome"] if judged else None,
                           "groups_cited": sum(bool(group & cited) for group in groups) if judged else None,
                           "judge_reason": score["model_reason"] if judged else None},
        "application": {"measured": False},
    }
    return {"utterance_id": request["utterance_id"], "retrieval_ns": elapsed, "base_bytes": base_bytes,
            "increment_bytes": increment_bytes, "downlink_bytes": base_bytes + increment_bytes,
            "observations_selected": len(selected), "stages": stages, **result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--groq-free-ledger", type=Path)
    options.add_argument("--audit-only", action="store_true")
    options.add_argument("--rules-only", action="store_true", help="Score the existing rules on the same selected observations")
    args = parser.parse_args()
    paths = {name: args.fixture / filename for name, filename in {"observations": "observations.jsonl",
              "requests": "requests.json", "labels": "labels.json", "config": "config.json"}.items()}
    records = read_observations(paths["observations"])
    requests = load_json(paths["requests"].read_bytes())
    labels = {(label["speaker_id"], label["utterance_id"]): label for label in load_json(paths["labels"].read_bytes())}
    config = load_json(paths["config"].read_bytes())
    live_model = args.groq_free_ledger is not None
    report = {"source": "authored holdout", "provider": "Groq Free" if live_model else None,
              "model": GROQ_MODEL if live_model else None,
              "evaluation_mode": "rules" if args.rules_only else "input-audit" if args.audit_only else "live-model",
              "inputs": {name: sha256(path.read_bytes()).hexdigest() for name, path in paths.items()}}

    def transport(job, metadata):
        if args.audit_only:
            metadata({"audit_only": True})
            return {"intent": None, "part_id": None, "evidence_ids": []}
        settings = provider_options(GROQ_URL, GROQ_MODEL, os.environ.get("SCENE_TOKEN_MODEL_API_KEY"),
                                    groq_free_ledger=args.groq_free_ledger, groq_wait=True)
        return request_json(job, GROQ_URL, GROQ_MODEL, reasoning_effort="low", max_completion_tokens=512,
                            record_response=metadata, **settings)

    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(encode(report).decode() + "\n")
        for request in requests:
            for mode in request["modes"]:
                label = labels[request["speaker_id"], request["utterance_id"]]
                result = run_case(records, config, request, label, mode, None if args.rules_only else transport)
                stream.write(encode(result).decode() + "\n")
                stream.flush()
                if live_model and not any(call.get("response_model") for call in result["measured_model_calls"]):
                    return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
