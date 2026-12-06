"""Compare question projections on a fixed, seeded synthetic corpus."""

import argparse
import math
from collections import defaultdict
from pathlib import Path
from time import perf_counter_ns

from run_persona_workbench_simulation import GUIDANCE, LEARNERS, simulate
from scene_token_question_knowledge import (
    accept_relationship_delivery, knowledge_stamp, plan_relationship_delivery, restore_requested_relationships,
)
from scene_token_question_projection import project_questions
from unity_observation_pipeline import encode, load_json, produce


SPEECH = {"speech", "native", "gap"}
MODALITIES = {
    "speech": SPEECH,
    "speech_pose": SPEECH | {"pose"},
    "speech_pose_operation": SPEECH | {"pose", "operation"},
    "speech_pose_operation_process": SPEECH | {"pose", "operation", "process"},
    "speech_pose_operation_process_relation": SPEECH | {"pose", "operation", "process", "relation"},
}
RAW = "raw_log"
INDEXED = "indexed_log"
TOKEN = "scene_token_full"
FULL_FIELDS = SPEECH | {"pose", "operation", "process", "relation"}
KNOWLEDGE = Path(__file__).resolve().parents[1] / "docs/fixtures/workbench-question-knowledge.json"
NO_RELATION = "speech_pose_operation_process"
SHARED_KNOWLEDGE = "shared_work_knowledge"
SHARED_WITH_RELATION = "shared_work_knowledge_with_relation"
KNOWLEDGE_VARIANTS = {
    SHARED_KNOWLEDGE: NO_RELATION,
    SHARED_WITH_RELATION: "speech_pose_operation_process_relation",
}


def encode_variant(records, variant):
    if variant == TOKEN:
        return encode(produce(records, {}))
    if variant == RAW:
        return encode(records)
    if variant == INDEXED:
        index = defaultdict(list)
        for record in records:
            index[record["kind"]].append(record)
        return encode(index)
    return encode([record for record in records if record["kind"] in MODALITIES[variant]])


def decode_variant(wire, variant):
    value = load_json(wire)
    if variant == TOKEN:
        return [event for token in value["tokens"] for event in token["events"]]
    if variant == INDEXED:
        return sorted((event for kind in FULL_FIELDS
                       for event in value.get(kind, [])), key=lambda event: event["sequence"])
    return value


def measure(records, variant, interval, knowledge):
    started = perf_counter_ns()
    representation = KNOWLEDGE_VARIANTS.get(variant, variant)
    wire = encode_variant(records, representation)
    events = decode_variant(wire, representation)
    if variant in KNOWLEDGE_VARIANTS:
        predictions = project_questions(events, knowledge=knowledge, max_grab_age_s=interval)
    elif interval is None:
        predictions = project_questions(events)
    else:
        windows = defaultdict(list)
        for event in events:
            windows[math.ceil(event["observed_at_s"] / interval)].append(event)
        predictions = [row for window in windows.values() for row in project_questions(window)]
    elapsed = perf_counter_ns() - started
    return {row["utterance_id"]: row for row in predictions}, len(wire), elapsed


def score(reference, prediction):
    target = prediction.get("target")
    highlight = prediction.get("highlight") or {}
    analysis = prediction.get("analysis") or {}
    correct = (
        target == reference["part"],
        highlight.get("part_id") == reference["part"] and highlight.get("position") == reference["part_position"],
        analysis.get("process_id") == reference["phase"] and analysis.get("part_id") == reference["part"],
    )
    claims = (target is not None, bool(highlight), bool(analysis))
    return dict(
        required_fields=3, correct_fields=sum(correct), claims=sum(claims),
        wrong_claims=sum(claim and not ok for claim, ok in zip(claims, correct)),
        clarification=int(bool(prediction.get("clarification"))),
        target_correct=int(correct[0]),
        mount_claims=int(bool(prediction.get("mount_candidate"))),
        mount_correct=int((prediction.get("mount_candidate") or {}).get("mount_id") == reference["correct_mount"]),
    )


def delivery_cases(records, knowledge):
    partial = {"version": knowledge["version"], "parts": {
        part: entry for part, entry in knowledge["parts"].items() if part != "upper-board"
    }}
    different = {**knowledge, "version": "different-version"}
    changed = {**knowledge, "parts": {**knowledge["parts"], "upper-board": {
        **knowledge["parts"]["upper-board"], "mount": "wrong-slot",
    }}}
    for name, offered, local in (
        ("matching", knowledge, knowledge), ("missing_entry", partial, partial),
        ("version_mismatch", different, different), ("content_mismatch", changed, changed),
        ("catalog_changed_after_offer", knowledge, partial),
    ):
        delivery = plan_relationship_delivery(records, knowledge, knowledge_stamp(offered))
        trusted, requests = accept_relationship_delivery(delivery, local)
        delivery = restore_requested_relationships(delivery, records, requests)
        if accept_relationship_delivery(delivery, local)[1]:
            raise ValueError("Relationship retry left unresolved references")
        predictions = project_questions(delivery["records"], knowledge=trusted)
        yield name, delivery, requests, {row["utterance_id"]: row for row in predictions}


def evaluate(seeds):
    catalog = KNOWLEDGE.read_bytes()
    knowledge = load_json(catalog)
    totals = defaultdict(lambda: defaultdict(int))
    negotiation = defaultdict(lambda: defaultdict(int))
    for seed in range(seeds):
        for learner in LEARNERS:
            for guidance in GUIDANCE:
                records, reference = simulate(seed, learner, guidance)
                for name, delivery, requests, predictions in delivery_cases(records, knowledge):
                    group = negotiation[name]
                    group["sessions"] += 1
                    group["omitted_relations"] += len(delivery["omitted"])
                    group["fallback_relations"] += len(delivery["transmitted_fallback"])
                    group["requested_relations"] += len(requests)
                    for question in reference["questions"]:
                        for key, value in score(question, predictions.get(question["utterance_id"], {})).items():
                            group[key] += value
                conditions = [(name, None) for name in (*MODALITIES, RAW, INDEXED, TOKEN)]
                # Use the same full observation stream to isolate the effect of losing cross-window context.
                conditions.extend((TOKEN, seconds) for seconds in (1, 2, 4))
                conditions.extend((SHARED_KNOWLEDGE, seconds) for seconds in (None, 0.1, 0.5, 2))
                conditions.append((SHARED_WITH_RELATION, None))
                matched = {}
                for name, interval in conditions:
                    predictions, size, elapsed = measure(records, name, interval, knowledge)
                    if name in (RAW, INDEXED, TOKEN) and interval is None:
                        matched[name] = predictions
                    group = totals[(learner, guidance, name, interval)]
                    group["sessions"] += 1
                    group["bytes"] += size
                    group["elapsed_ns"] += elapsed
                    group["questions"] += len(reference["questions"])
                    for question in reference["questions"]:
                        for key, value in score(question, predictions.get(question["utterance_id"], {})).items():
                            group[key] += value
                if not matched[RAW] == matched[INDEXED] == matched[TOKEN]:
                    raise ValueError("Same-information representation comparison diverged")
    rows = []
    for (learner, guidance, variant, interval), group in totals.items():
        rows.append(dict(learner=learner, guidance=guidance, variant=variant,
                         context_window_s=interval if variant not in KNOWLEDGE_VARIANTS else None,
                         max_grab_age_s=interval if variant in KNOWLEDGE_VARIANTS else None, **group,
                         retention_rate=group["correct_fields"] / group["required_fields"] if group["required_fields"] else None,
                         wrong_claim_rate=group["wrong_claims"] / group["claims"] if group["claims"] else None))
    return dict(schema="workbench-question-evaluation/1", seeds=seeds,
                shared_catalog_version=knowledge["version"], shared_catalog_file_bytes=len(catalog),
                reference_origin="simulator_state", rows=rows, knowledge_delivery=negotiation)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seeds", type=int, default=20)
    args = parser.parse_args()
    if args.seeds < 1:
        parser.error("--seeds must be positive")
    report = evaluate(args.seeds)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as output:
        output.write(encode(report))


if __name__ == "__main__":
    main()
