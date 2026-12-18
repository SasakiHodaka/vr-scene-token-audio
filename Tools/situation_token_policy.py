"""Query-blind, explainable information selection from observed work events."""
from __future__ import annotations

from collections import Counter

STALL_THRESHOLD_SECONDS = 12
FAILURE_ACTIONS = {"reject", "error", "failed", "undo"}
SUPPORT_WORDS = ("help", "stuck", "cannot", "can't", "why", "where", "which", "?", "助け", "できない", "なぜ")


def inspect_observations(events: list[dict], stall_threshold: int = STALL_THRESHOLD_SECONDS) -> dict:
    """Summarize observable events; no question, answer key, or future result is accepted."""
    operations = [event for event in events if event.get("kind") == "operation"]
    operations.sort(key=lambda event: event["t"])
    gaps = [b["t"] - a["t"] for a, b in zip(operations, operations[1:])]
    counts = Counter(event.get("action", "") for event in events)
    failure = any(event.get("kind") in {"failure", "rejected"} or
                  event.get("action", "").lower() in FAILURE_ACTIONS for event in events)
    phase_change = any(event.get("kind") == "phase_transition" for event in events)
    support_request = any(event.get("kind") == "support_request" or
                          (event.get("kind") == "speech" and
                           any(word in event.get("text", "").lower() for word in SUPPORT_WORDS))
                          for event in events)
    repeated_target = any(a.get("target") and a.get("target") == b.get("target")
                          for a, b in zip(operations, operations[1:]))
    stall = any(gap >= stall_threshold for gap in gaps)
    reasons = [name for name, active in (
        ("failure_or_rejection", failure), ("stall", stall),
        ("phase_transition", phase_change), ("support_request", support_request),
        ("repeated_target", repeated_target)) if active]
    return {"operation_count": len(operations), "max_gap_seconds": max(gaps, default=0),
            "failure_or_rejection": failure, "phase_transition": phase_change,
            "support_request": support_request, "repeated_target": repeated_target,
            "reasons": reasons, "layout": "full" if reasons else "summary"}


def select_layout(events: list[dict], stall_threshold: int = STALL_THRESHOLD_SECONDS) -> str:
    """Select before query handling, using only observations."""
    return inspect_observations(events, stall_threshold)["layout"]


def select_detail_records(events: list[dict], stall_threshold: int = STALL_THRESHOLD_SECONDS) -> list[dict]:
    """Retain only incident-relevant event fields, with operation sequence references."""
    ordered = sorted(enumerate(events), key=lambda row: row[1]["t"])
    ops = [(source_index, event) for source_index, event in ordered
           if event.get("kind") == "operation"]
    selected: dict[int, set[str]] = {}

    def add(source_index: int, fields: set[str]):
        selected.setdefault(source_index, set()).update(fields)

    def neighbors(time: int):
        before = [(idx, event) for idx, event in ops if event["t"] <= time]
        after = [(idx, event) for idx, event in ops if event["t"] >= time]
        return ([before[-1]] if before else []) + ([after[0]] if after else [])

    for source_index, event in ordered:
        kind = event.get("kind")
        action = event.get("action", "").lower()
        if kind in {"failure", "rejected"} or action in FAILURE_ACTIONS:
            add(source_index, {"kind", "t", "action", "target", "reason"})
            for index, operation in neighbors(event["t"]):
                add(index, {"kind", "sequence", "t", "action", "target"})
        elif kind == "phase_transition":
            add(source_index, {"kind", "t", "from", "to"})
            for index, operation in neighbors(event["t"]):
                add(index, {"kind", "sequence", "t", "action", "target"})
        elif kind == "support_request" or (kind == "speech" and
                any(word in event.get("text", "").lower() for word in SUPPORT_WORDS)):
            add(source_index, {"kind", "t", "text", "target"})
            for index, operation in neighbors(event["t"]):
                add(index, {"kind", "sequence", "t", "action", "target"})

    for left, right in zip(ops, ops[1:]):
        gap = right[1]["t"] - left[1]["t"]
        if gap >= stall_threshold:
            for source_index, operation in (left, right):
                add(source_index, {"kind", "sequence", "t", "action", "target"})
        if left[1].get("target") and left[1].get("target") == right[1].get("target"):
            for source_index, operation in (left, right):
                add(source_index, {"kind", "sequence", "t", "action", "target"})

    sequence = {source_index: number for number, (source_index, _) in enumerate(ops)}
    records = []
    for source_index, _ in ordered:
        fields = selected.get(source_index)
        if not fields:
            continue
        event = events[source_index]
        record = {field: event[field] for field in sorted(fields)
                  if field in event and field not in {"sequence"}}
        if event.get("kind") == "operation":
            record["sequence"] = sequence[source_index]
        records.append(record)
    return records
