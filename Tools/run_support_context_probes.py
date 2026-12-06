"""Deterministic counterexamples for conditional Scene Token delivery."""

import argparse
import csv
import json
from pathlib import Path

from run_support_context_simulation import encode


COMMON = {"speech", "work", "relations"}
EXTRA = {"profile", "trend"}
FORMATS = ("C4", "C5", "sender_error", "sender_intent", "request", "raw_log", "indexed_log")


def restore(messages, deadline):
    latest = {}
    for arrival, field, record in sorted(messages, key=lambda message: message[0]):
        if arrival > deadline:
            continue
        previous = latest.get(field)
        if previous is None or record["sequence"] > previous["sequence"]:
            latest[field] = record
    return {
        field: record for field, record in latest.items()
        if record["observed_at"] <= deadline <= record["valid_until"]
    }


def decide(records, purpose):
    def read(name):
        if name not in records:
            missing.add(name)
            return None
        used.add(name)
        return records[name]["value"]

    missing, used = set(), set()
    if purpose == "context":
        action = read("relations")
    elif purpose == "audio":
        speaking, assigned = read("speech"), read("relations")
        action = "prioritize" if speaking and assigned == "learner" else "normal"
    elif purpose == "expert":
        policy = read("profile")
        action = {"direct": "explain", "question": "ask"}.get(policy)
    elif purpose == "skill":
        level = read("profile")
        action = {"novice": "hint", "experienced": "watch"}.get(level)
    elif purpose == "trend":
        asked = read("speech")
        error = read("work")
        action = "watch"
        if asked or error:
            streak = read("trend")
            action = "ask_cause" if streak is not None and streak >= 2 else "hint"
    else:
        raise ValueError(f"Unknown purpose: {purpose}")
    return ("hold" if missing else action), missing, used


def wire(records, mode):
    if mode == "raw_log":
        return b"".join(encode(dict(record, field=field)) + b"\n" for field, record in records.items())
    if mode == "indexed_log":
        return encode(records)
    return encode({"schema": "support-context-probe/1", "observations": records})


def evaluate(case, mode, omit=None):
    source = {
        field: dict(value=value, sequence=2, observed_at=0, valid_until=case.get("valid_until", 10),
                    evidence_id=f'{case["id"]}/{field}/2')
        for field, value in case["values"].items() if field != omit
    }
    fields = COMMON | ({"profile"} if mode == "C4" else EXTRA)
    if mode in {"sender_error", "request"}:
        fields = COMMON | (EXTRA if mode == "sender_error" and case["sender_error"] else set())
    purpose_bytes = 0
    if mode == "sender_intent":
        # The receiver declares its purpose before the initial delivery.
        purpose_bytes = len(encode({"purpose": case["purpose"]}))
        _, _, used = decide(source, case["purpose"])
        fields = COMMON | (used & EXTRA)
    initial = {field: record for field, record in source.items() if field in fields}
    delays = case.get("delays", {})
    lost = case.get("lost", [])
    deadline = case.get("deadline", 5)
    messages = [(delays.get(field, 1), field, record)
                for field, record in initial.items() if field not in lost]
    old_field = case.get("old_field")
    old_wire = 0
    if old_field in initial:
        old = dict(initial[old_field], value=case["old_value"], sequence=1, observed_at=-1,
                   evidence_id=f'{case["id"]}/{old_field}/1')
        messages.append((case.get("old_arrival", 4), old_field, old))
        old_wire = len(wire({old_field: old}, mode))
    request_bytes = response_bytes = 0
    if mode == "request":
        _, required, _ = decide(restore(messages, 1), case["purpose"])
        requested = required & EXTRA
        if requested:
            request_bytes = len(encode({"request": sorted(requested), "minimum_sequence": 2}))
            response = {field: source[field] for field in sorted(requested) if field in source}
            response_bytes = len(encode({"response": response}))
            arrival = 1 + case.get("reference_round_trip", 2)
            messages.extend((arrival, field, record) for field, record in response.items()
                            if field not in case.get("reference_lost", []))
    restored = restore(messages, deadline)
    result, missing, used = decide(restored, case["purpose"])
    initial_bytes = len(wire(initial, mode)) + old_wire
    return dict(case=case["id"], axis=case["axis"], purpose=case["purpose"], mode=mode, omitted=omit or "",
                expected=case["expected"], actual=result, correct=int(result == case["expected"]),
                false_assertion=int(result != case["expected"] and result != "hold"),
                missing="|".join(sorted(missing)),
                evidence="|".join(restored[field]["evidence_id"] for field in sorted(used)),
                initial_bytes=initial_bytes, purpose_bytes=purpose_bytes, request_bytes=request_bytes,
                response_bytes=response_bytes,
                total_bytes=initial_bytes + purpose_bytes + request_bytes + response_bytes, deadline=deadline)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    rows = [evaluate(case, mode) for case in cases for mode in FORMATS]
    rows += [evaluate(case, "C5", field) for case in cases if case["axis"] != "delivery"
             for field in case["values"]]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(cases)} deterministic probes; {len(rows)} comparisons")


if __name__ == "__main__":
    main()
