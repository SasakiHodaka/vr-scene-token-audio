"""Compare information representations on saved v1 observations and authored cases."""

import argparse
import csv
import hashlib
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from scene_token_collaboration import validate
from unity_observation_pipeline import encode, key, load_json


MODES = ("detail", "summary", "reference", "summary_reference")
HOLD = "hold"


def saved_groups(root):
    tokens = [load_json((root / f"{i}.json").read_bytes()) for i in range(6)]
    for token in tokens:
        validate(token)
    return groups_from_tokens(tokens)


def groups_from_tokens(tokens):
    last = tokens[-1]
    states = last["state"]["entities"]
    events = [event for token in tokens for event in token["events"]]
    assignment = last["relations"].get("assignment")
    return {
        "spatial": {
            "part": states.get(key("object", "motor", "position")),
            "observer": states.get(key("actor", "B", "position")),
        },
        "process": {
            "current": last["state"]["processes"].get("P01"),
            "transitions": [event for event in events if event["kind"] == "process" and event["process_id"] == "P01"],
        },
        "operation": {"events": [event for event in events if event["kind"] == "operation" and event["object_id"] == "motor"]},
        "speech": {
            "target": last["relations"].get("target"),
            "markers": [event for event in events if event["kind"] == "speech" and event["utterance_id"] == "S01"],
        },
        "evidence": {
            "relation": assignment,
            "observation": last["metadata"]["evidence"].get(assignment["evidence_id"]) if assignment else None,
        },
    }


def statistics(group, detail):
    if group == "spatial":
        if not detail.get("part") or not detail.get("observer"):
            return {}
        x = detail["part"]["value"]["x"] - detail["observer"]["value"]["x"]
        return {"horizontal_side": "right" if x > 0 else "left" if x < 0 else "aligned"}
    if group == "process":
        current = detail.get("current")
        return {"state": current["value"]} if current and current["value"] is not None else {}
    if group == "operation":
        if "outcomes" in detail:
            streak = 0
            for outcome in reversed(detail["outcomes"]):
                if outcome != "failure":
                    break
                streak += 1
            return {"failures": detail["outcomes"].count("failure"), "streak": streak}
        return {"attach_count": sum(event["action"] == "attach" for event in detail["events"])} if "events" in detail else {}
    if group == "speech":
        if "target" in detail:
            target = detail["target"]
            return {"target": target["target"]} if target and not target["retracted"] and target["target"] else {}
        return {"urgency": detail["urgency"]} if "urgency" in detail else {}
    if group == "skill":
        scores = detail.get("unassisted_trials")
        return {"independent_success_rate": scores.count(True) / len(scores)} if scores else {}
    if group == "evidence":
        relation = detail.get("relation")
        if not relation:
            return {}
        return {"assignee_state": "withdrawn" if relation["retracted"] else relation["target"],
                "evidence_id": relation["evidence_id"]}
    raise ValueError(group)


def answer(detail, summary, query):
    if query == "guidance":
        if "streak" in summary:
            return "ask_cause" if summary["streak"] >= 2 else "hint"
    elif query == "fading":
        if "independent_success_rate" in summary:
            return "watch" if summary["independent_success_rate"] >= 0.75 else "prompt"
    elif query == "urgent_route":
        if "urgency" in summary:
            return "relay" if summary["urgency"] else "ordinary"
    elif query in summary:
        return summary[query]
    elif detail is not None:
        if query == "position" and detail.get("part"):
            return detail["part"]["value"]
        if query == "transitions" and "transitions" in detail:
            return [event["process_state"] for event in detail["transitions"]]
        if query == "operations" and "events" in detail:
            return [event["action"] for event in detail["events"]]
        if query == "marker_actions" and "markers" in detail:
            return [event["action"] for event in detail["markers"]]
        if query == "exact_transcript":
            return detail.get("transcript", HOLD)
        if query == "trial_order":
            return detail.get("unassisted_trials", HOLD)
        if query == "root_source" and detail.get("observation"):
            return detail["observation"]["source"]
    return HOLD


def evaluate(case, source, mode):
    started = perf_counter_ns()
    group = case["group"]
    payload = {}
    if mode == "detail":
        payload["detail"] = source
    if mode in {"summary", "summary_reference"}:
        payload["summary"] = statistics(group, source)
    if mode in {"reference", "summary_reference"}:
        payload["reference"] = {"id": case["bundle"], "version": 1,
                                "sha256": hashlib.sha256(encode(source)).hexdigest()}
    primary = encode(payload)
    received = load_json(primary)
    detail = received.get("detail")
    summary = statistics(group, detail) if detail is not None else received.get("summary", {})
    actual = answer(detail, summary, case["query"])
    initial = actual
    request = response = b""
    if actual == HOLD and "reference" in received:
        reference = received["reference"]
        request = encode(reference)
        if case.get("available", True):
            response = encode({"detail": source})
            if case.get("fetch_tick", 1) <= case.get("deadline", 2):
                detail = load_json(response)["detail"]
                if hashlib.sha256(encode(detail)).hexdigest() != reference["sha256"]:
                    raise ValueError("Fetched content hash does not match")
                actual = answer(detail, statistics(group, detail), case["query"])
    expected = case["expected"]
    should_hold = expected == HOLD or mode in case.get("expected_hold_modes", [])
    return dict(case=case["id"], scene=case["scene"], source=case["source"], group=group,
                purpose=case["purpose"], query=case["query"], mode=mode, expected=expected,
                initial=initial, actual=actual, correct=int(actual == expected),
                false_assertion=int(actual != HOLD and actual != expected),
                expected_hold=int(should_hold), appropriate_hold=int(actual == HOLD and should_hold),
                root_query=int(case["query"] == "root_source"),
                root_resolved=int(case["query"] == "root_source" and actual == expected and actual != HOLD),
                primary_bytes=len(primary), request_bytes=len(request), response_bytes=len(response),
                total_bytes=len(primary) + len(request) + len(response),
                processing_us=(perf_counter_ns() - started) / 1000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tokens", type=Path)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--repeats", type=int, default=9)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    groups = saved_groups(args.tokens)
    fixture = load_json(args.fixture.read_bytes())
    bundles = {**groups, **fixture["synthetic"]}
    rows = []
    for case in fixture["cases"]:
        for mode in MODES:
            samples = [evaluate(case, bundles[case["bundle"]], mode) for _ in range(args.repeats)]
            row = samples[0]
            row["processing_us"] = median(sample["processing_us"] for sample in samples)
            rows.append(row)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(fixture['cases'])} questions, {len(rows)} comparisons")


if __name__ == "__main__":
    main()
