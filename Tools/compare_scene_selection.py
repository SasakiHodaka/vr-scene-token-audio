"""Compare fixed and request-driven representations on held-out requests."""

import argparse
import csv
import hashlib
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from compare_context_representations import HOLD, answer, groups_from_tokens, statistics
from scene_token_collaboration import export_frame, validate
from unity_observation_pipeline import SCHEMA, encode, load_json, produce, read_observations

CONDITIONS = ("C1", "C2", "C3", "C4", "C5", "C6", "C6_before")
MATCHED = ("C6", "C7", "C8", "C9")
SUMMARY_QUERIES = {"horizontal_side", "state", "attach_count", "guidance", "independent_success_rate",
                   "fading", "target", "urgent_route", "assignee_state"}


@dataclass(frozen=True)
class Requirement:
    group: str
    query: str
    deadline: int
    reference_budget: int
    joining: bool = False
    cached: bool = False
    require_root: bool = False
    followup_audit: bool = False


def select(requirement, improved=True):
    """Select from request facts, without the answer or actual reference outcome."""
    summary_ok = requirement.query in SUMMARY_QUERIES
    if improved and requirement.require_root:
        return "detail", "complete"
    if requirement.cached and not requirement.joining and not summary_ok:
        return "reference", "delta"
    if summary_ok:
        return ("summary", "complete") if improved and not requirement.followup_audit else ("summary_reference", "demand")
    if requirement.joining or requirement.reference_budget > requirement.deadline:
        return "detail", "complete"
    return "reference", "demand"


def synthetic_observation(group, bundle):
    return {"schema": SCHEMA, "session_id": f"synthetic-{group}", "clock_id": "fixture-clock",
            "coordinate_frame": "unity_world", "execution_mode": "unity_runtime_unverified",
            "sequence": 1, "event_id": f"synthetic-{group}/1", "observed_at_s": 0,
            "kind": "native", "source": "authored_fixture", "bundle": bundle}


def pack_frames(records, config):
    packet = produce(records, config)
    return [export_frame(packet, frame) for frame in packet["tokens"]]


def extract(frames, group):
    for frame in frames:
        validate(frame)
    first = next(event for frame in frames for event in frame["events"])
    return first["bundle"] if first["source"] == "authored_fixture" else groups_from_tokens(frames)[group]


def encode_primary(condition, records, config, frames, source, requirement):
    if condition == "C1":
        return encode(config) + b"\n" + b"".join(encode(row) + b"\n" for row in records), "detail", "complete"
    if condition == "C2":
        return encode({"config": config, "by_sequence": {str(row["sequence"]): row for row in records}}), "detail", "complete"
    if condition == "C3":
        return encode(frames), "detail", "complete"
    fixed = {"C4": ("summary", "complete"), "C5": ("summary_reference", "demand")}
    representation, delivery = fixed[condition] if condition in fixed else select(requirement, condition == "C6")
    payload = {}
    if representation == "detail":
        payload["detail"] = source
    if representation in {"summary", "summary_reference"}:
        payload["summary"] = statistics(requirement.group, source)
    if representation in {"reference", "summary_reference"}:
        meta = frames[-1]["metadata"]
        payload["reference"] = {"id": f'{meta["session_id"]}/{requirement.group}', "version": meta["index"],
                                "sha256": hashlib.sha256(encode(source)).hexdigest()}
    return payload, representation, delivery


def encode_matched(condition, payload, context):
    values = {"context": context, **payload}
    if condition == "C7":
        return b"".join(encode([name, value]) + b"\n" for name, value in values.items()), 0, 0
    if condition == "C8":
        start = perf_counter_ns()
        index = dict(values.items())
        index_us = (perf_counter_ns() - start) / 1000
        wire = encode(index)
        return wire, index_us, len(wire)
    if condition == "C9":
        detail = payload.get("detail", {})
        event_keys = {"events", "markers", "transitions", "outcomes", "unassisted_trials", "transcript"}
        relation_keys = {"target", "relation"}
        state = {"detail": {k: v for k, v in detail.items() if k not in event_keys | relation_keys}}
        if "summary" in payload:
            state["summary"] = payload["summary"]
        return encode({"metadata": context, "state": state,
                       "events": {k: v for k, v in detail.items() if k in event_keys},
                       "relations": {k: v for k, v in detail.items() if k in relation_keys},
                       "references": [payload["reference"]] if "reference" in payload else [],
                       "has_detail": "detail" in payload}), 0, 0
    return encode(values), 0, 0


def decode_matched(condition, wire):
    if condition == "C7":
        return dict(load_json(line) for line in wire.splitlines())
    payload = load_json(wire)
    if condition != "C9":
        return payload
    decoded = {"context": payload["metadata"]}
    if payload["has_detail"]:
        decoded["detail"] = {**payload["state"]["detail"], **payload["events"], **payload["relations"]}
    if "summary" in payload["state"]:
        decoded["summary"] = payload["state"]["summary"]
    if payload["references"]:
        decoded["reference"] = payload["references"][0]
    return decoded


def receive_baseline(condition, wire, group):
    if condition == "C1":
        header, *lines = wire.splitlines()
        frames = pack_frames([load_json(line) for line in lines], load_json(header))
    elif condition == "C2":
        decoded = load_json(wire)
        indexed = decoded["by_sequence"]
        frames = pack_frames([indexed[str(i)] for i in range(1, len(indexed) + 1)], decoded["config"])
    else:
        frames = load_json(wire)
    return extract(frames, group)


def evaluate(case, requirement, records, config, condition, frames, source, cached=None, matched=False):
    started = perf_counter_ns()
    primary, representation, delivery = encode_primary("C6" if matched else condition,
                                                        records, config, frames, source, requirement)
    index_us = index_bytes = 0
    if matched:
        meta = frames[-1]["metadata"]
        context = {k: meta[k] for k in ("session_id", "clock_id", "at_s", "last_sequence")}
        wire, index_us, index_bytes = encode_matched(condition, primary, context)
    else:
        wire = primary if isinstance(primary, bytes) else encode(primary)
    sender_us = (perf_counter_ns() - started) / 1000
    started = perf_counter_ns()
    request = response = b""
    wait = 0
    if condition in ("C1", "C2", "C3"):
        detail = receive_baseline(condition, wire, requirement.group)
        summary = statistics(requirement.group, detail)
    else:
        received = decode_matched(condition, wire) if matched else load_json(wire)
        if matched and received != {"context": context, **primary}:
            raise ValueError("Matched format changed the selected information")
        detail = received.get("detail")
        summary = statistics(requirement.group, detail) if detail is not None else received.get("summary", {})
        if delivery == "delta":
            if cached is not None and hashlib.sha256(cached).hexdigest() == received["reference"]["sha256"]:
                detail = load_json(cached)
                summary = statistics(requirement.group, detail)
        elif "reference" in received and answer(detail, summary, requirement.query) == HOLD:
            request = encode(received["reference"])
            if case.get("reference_available", True):
                response = encode({"detail": source})
                wait = case.get("reference_tick", 1)
                if wait <= requirement.deadline:
                    candidate = load_json(response)["detail"]
                    if hashlib.sha256(encode(candidate)).hexdigest() == received["reference"]["sha256"]:
                        detail = candidate
                        summary = statistics(requirement.group, detail)
            else:
                wait = requirement.deadline
    actual = answer(detail, summary, requirement.query)
    receiver_us = (perf_counter_ns() - started) / 1000
    expected = case["expected"]
    allowed_hold = expected == HOLD or ("C6" if matched else condition) in case.get("acceptable_hold", [])
    return dict(case=case["id"], scenario=case["scene"], source=case["source"], purpose=case["purpose"],
                condition=condition, representation=representation, delivery=delivery, expected=expected,
                actual=actual, correct=int(actual == expected), false_assertion=int(actual != HOLD and actual != expected),
                expected_hold=int(allowed_hold), appropriate_hold=int(actual == HOLD and allowed_hold),
                primary_bytes=len(wire), fetch_bytes=len(request) + len(response),
                total_bytes=len(wire) + len(request) + len(response),
                decision_tick=min(wait, requirement.deadline), sender_us=sender_us, receiver_us=receiver_us,
                index_build_us=index_us, retained_index_json_bytes=index_bytes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--matched", action="store_true", help="Compare C6–C9 using identical selected information")
    args = parser.parse_args()
    saved = read_observations(args.observations)
    config = load_json(args.config.read_bytes())
    fixture = load_json(args.fixture.read_bytes())
    output = []
    for case in fixture["cases"]:
        requirement = Requirement(**case["request"])
        if case["source"] == "unity_saved":
            records = [row for row in saved if row["observed_at_s"] <= case["cutoff"]]
            work_config = config
        else:
            records = [synthetic_observation(requirement.group, fixture["synthetic"][case["bundle"]])]
            work_config = {}
        def prepare():
            start = perf_counter_ns()
            prepared = pack_frames(records, work_config)
            extraction_start = perf_counter_ns()
            extracted = extract(prepared, requirement.group)
            end = perf_counter_ns()
            return prepared, extracted, (end - start) / 1000, (end - extraction_start) / 1000

        prepared_samples = [prepare() for _ in range(9)]
        frames, detail, _, _ = prepared_samples[0]
        preparation_us = median(sample[2] for sample in prepared_samples)
        extraction_us = median(sample[3] for sample in prepared_samples)
        cached = None
        if requirement.cached:
            if case["source"] != "unity_saved" or case["cache_cutoff"] >= case["cutoff"]:
                raise ValueError("Cache must come from an earlier saved observation cutoff")
            previous = [row for row in records if row["observed_at_s"] <= case["cache_cutoff"]]
            cached = encode(extract(pack_frames(previous, work_config), requirement.group))
        for condition in MATCHED if args.matched else CONDITIONS:
            samples = [evaluate(case, requirement, records, work_config, condition, frames, detail, cached, args.matched)
                       for _ in range(9)]
            row = samples[0]
            for field in ("sender_us", "receiver_us", "index_build_us"):
                row[field] = median(sample[field] for sample in samples)
            row["sender_preparation_us"] = 0 if condition in ("C1", "C2") else preparation_us
            row["sender_extraction_us"] = 0 if condition in ("C1", "C2") else extraction_us
            output.append(row)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=output[0])
        writer.writeheader()
        writer.writerows(output)
    print(f"{len(fixture['cases'])} held-out requests, {len(output)} comparisons")


if __name__ == "__main__":
    main()
