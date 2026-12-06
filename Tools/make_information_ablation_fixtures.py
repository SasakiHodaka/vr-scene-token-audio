"""Freeze author-draft queries separately from observations; no receiver calls.

This is development evidence, not independent annotation.
"""
import copy
from pathlib import Path
from offline_scene_token import encode, load_json

ROOT = Path(__file__).resolve().parents[1]


def question(qid, family, query, value):
    return {"id": qid, "family": family, "query": query,
            "expected": {"status": "unknown" if value is None else "known", "value": value}}


def state_questions(process, state, speaker, speaking, evidence, fresh_now, fresh, operation=None):
    base = {"domain": "process", "entity": process, "field": "state"}
    return [question("process", "state", {"kind": "state", **base}, state),
            question("speaking", "state", {"kind": "state", "domain": "audio", "entity": speaker+"/u1", "field": "speaking"}, speaking),
            question("operation", "state", {"kind": "state", "domain": "operation", "entity": "leg", "field": "event"}, operation),
            question("source", "evidence", {"kind": "evidence", **base}, evidence),
            question("freshness", "time", {"kind": "fresh", "domain": "spatial", "entity": "pair", "field": "distance_m", "now": fresh_now, "max_age": 3}, fresh)]


def generate(output):
    output = Path(output)
    if output.exists(): raise ValueError("Refusing to overwrite fixtures")
    output.mkdir(parents=True)
    cases, pairs = [], []
    def add(case_id, source, catalog, questions, audio=False):
        source_name = case_id+"-source.json"
        (output/source_name).write_bytes(encode(source))
        truth_name = case_id+"-queries.json"
        (output/truth_name).write_bytes(encode({"annotation_status": "author_draft", "questions": questions}))
        row = {"id": case_id, "type": "audio" if audio else "context", "input": source_name, "queries": truth_name}
        if not audio:
            row["catalog"] = "catalog.json" if catalog is None else "dense-catalog.json"
        cases.append(row)

    catalog = load_json((ROOT/"docs/fixtures/context-synthetic-catalog-v1.json").read_bytes())
    (output/"catalog.json").write_bytes(encode(catalog))
    # Values below are hand-authored, not calculated from the implementation.
    specs = [
        ("failed-retry", "completed", "release", "e9", 10, 1, ["started", "completed"]),
        ("wrong-part", "completed", "attach", "e11", 12, 2, ["started", "completed"]),
        ("rework", "completed", "attach", "e12", 13, 2, ["started", "completed", "started", "completed"]),
        ("interrupt-resume", "completed", "attach", "e11", 12, 2, ["started", "paused", "started", "completed"]),
        ("unobserved-failure", "paused", None, "e5", 7, 0, ["started", "paused"])]
    for name, state, operation, evidence, now, count, history in specs:
        doc = load_json((ROOT/f"docs/fixtures/avsp-validation-v1/{name}-observations.json").read_bytes())
        qs = state_questions("assembly", state, "novice", False, evidence, now, False, operation)
        qs += [question("grabs", "event", {"kind": "count", "domain": "operation", "field": "event", "equals": "grab"}, count),
               question("process-history", "order", {"kind": "history", "domain": "process", "field": "state"}, history),
               question("speech-time", "time", {"kind": "physical_before", "domain": "audio", "left_sequence": 2, "right_sequence": 4}, True),
               question("target", "relation", {"kind": "target", "speaker": "novice", "utterance": "u1", "listener": "expert"}, None)]
        add(name, doc, None, qs)

    audio = load_json((ROOT/"docs/fixtures/audio-bridge-source-v1.json").read_bytes())
    for case_id, target in (("audio-motors", "motors"), ("audio-wiring", "wiring")):
        source = copy.deepcopy(audio); source["relations"][0]["process_id"] = target
        qs = state_questions("wiring", "started", "A", True, "e9", 5, True)
        common = {"speaker": "A", "utterance": "u1", "listener": "B"}
        qs += [question("target", "relation", {"kind": "target", **common}, target),
               question("assignment", "relation", {"kind": "assigned", **common}, "wiring"),
               question("relevance", "application", {"kind": "relevant", **common}, True),
               question("speech-history", "order", {"kind": "history", "domain": "audio", "field": "speaking"}, [True, False, True, True])]
        add(case_id, source, None, qs, audio=True)
    pairs.append({"left": "audio-motors", "right": "audio-wiring", "profile": "no_relations", "different_question": "target"})

    dense_catalog = copy.deepcopy(catalog)
    dense_catalog["scope"]["objects"] = ["leg"]
    dense_catalog["object_process"] = {"leg": "assembly"}
    (output/"dense-catalog.json").write_bytes(encode(dense_catalog))
    rows = [(0, 0, "process", {"process_id": "assembly", "state": "started"}),
            (.2, .5, "operation", {"object_id": "leg", "actor_id": "novice", "event": "grab"}),
            (.3, .5, "operation", {"object_id": "leg", "actor_id": "novice", "event": "release"}),
            (.4, .9, "operation", {"object_id": "leg", "actor_id": "novice", "event": "grab"})]
    dense = {"schema": "scene-token-avsp/1.1", "session_id": "dense-counterexample", "clock_id": "dense-clock",
             "coordinate_frame": "unity_world_m_listener_local_direction", "provenance": "synthetic",
             "events": [dict(event_id="e"+str(i), sequence=i, occurred_at_s=t, observed_at_s=o, domain=d, facts=f)
                        for i, (t, o, d, f) in enumerate(rows, 1)]}
    variants = [("dense-two", dense, 2, ["grab", "release", "grab"], True, "e4")]
    once = copy.deepcopy(dense); once["events"][1]["facts"]["event"] = "release"
    variants.append(("dense-one", once, 1, ["release", "release", "grab"], True, "e4"))
    reversed_time = copy.deepcopy(dense)
    reversed_time["events"][1]["occurred_at_s"] = .35; reversed_time["events"][2]["occurred_at_s"] = .1
    variants.append(("dense-time-reversed", reversed_time, 2, ["grab", "release", "grab"], False, "e4"))
    alternate_evidence = copy.deepcopy(dense)
    for event in alternate_evidence["events"]: event["event_id"] = "z" + str(event["sequence"])
    variants.append(("dense-other-source", alternate_evidence, 2, ["grab", "release", "grab"], True, "z4"))
    for case_id, doc, count, history, physical, evidence in variants:
        qs = [question("current", "state", {"kind": "state", "domain": "process", "entity": "assembly", "field": "state"}, "started"),
              question("last-operation", "state", {"kind": "state", "domain": "operation", "entity": "leg", "field": "event"}, "grab"),
              question("grabs", "event", {"kind": "count", "domain": "operation", "field": "event", "equals": "grab"}, count),
              question("history", "order", {"kind": "history", "domain": "operation", "field": "event"}, history),
              question("physical-order", "time", {"kind": "physical_before", "domain": "operation", "left_sequence": 2, "right_sequence": 3}, physical),
              question("source", "evidence", {"kind": "evidence", "domain": "operation", "entity": "leg", "field": "event"}, evidence)]
        add(case_id, doc, dense_catalog, qs)
    pairs.extend([{"left": "dense-two", "right": "dense-one", "profile": "no_events", "different_question": "grabs"},
                  {"left": "dense-two", "right": "dense-time-reversed", "profile": "no_time", "different_question": "physical-order"},
                  {"left": "dense-two", "right": "dense-other-source", "profile": "no_evidence", "different_question": "source"}])
    (output/"suite.json").write_bytes(encode({"annotation_status": "author_draft", "contract": "F", "cases": cases,
                                             "counterexample_pairs": pairs}))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(__doc__); parser.add_argument("output")
    generate(parser.parse_args().output)
