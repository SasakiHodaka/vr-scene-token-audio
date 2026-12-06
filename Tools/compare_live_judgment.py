"""Frozen E1–E4 replay protocol. Run with a raw Unity observation JSONL and a new report path."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, median
from time import perf_counter_ns

from compare_scene_selection import Requirement, select
from unity_observation_pipeline import encode, read_observations

MODES = ("E1", "E2", "E3", "E4")
PROFILES = ("full", "latest", "missing_attach", "missing_empty")
QUESTIONS = {
    "Q1": "SDK completed flag, with source ID",
    "Q2": "last operation in the current interval, or explicit empty interval",
    "Q3": "session-to-date attachment count and contributing IDs",
    "Q4": "all operation records in observed sequence, including times",
    "Q5": "full source record of the current SDK state",
    "Q6": "independently recount attachments from complete received event coverage",
}
FIXED = {
    "E1": {"state"},
    "E2": {"events"},
    "E3": {"state", "root", "events", "count"},
}


def select_fields(mode, question, profile):
    if mode in FIXED:
        return FIXED[mode]
    # Use the existing declaration-driven summary/detail decision. No cache or
    # reference service is assumed. Keep the same section encodings as E3.
    query = {"Q1": "state", "Q3": "attach_count"}.get(question, question)
    rule = Requirement("assembly", query, deadline=0, reference_budget=1,
                       joining=profile == "latest",
                       require_root=question in {"Q2", "Q4", "Q5", "Q6"})
    representation, _ = select(rule)
    if representation == "summary":
        return {"state"} if question == "Q1" else {"count"}
    return {"root"} if question == "Q5" else {"events"}


def attachments(events):
    return [e for e in events if e["kind"] == "operation" and e["action"] == "attach"]


def checkpoints(frames):
    """Choose up to four evenly spaced eligible indices, including both endpoints."""
    eligible = []
    attach_index = empty_index = None
    for frame in frames:
        i = frame["index"]
        if attach_index is not None and empty_index is not None and frame["state"]:
            eligible.append((i, attach_index, empty_index))
        if i > 0:
            if attachments(frame["events"]):
                attach_index = i
            else:
                empty_index = i
    if not eligible:
        raise ValueError("No eligible checkpoint with both prior gap types and known SDK state")
    return [eligible[i] for i in sorted({round(k * (len(eligible) - 1) / 3) for k in range(4)})]


def answer(question, wire):
    frames = json.loads(wire)
    last = frames[-1]
    complete = [f["index"] for f in frames] == list(range(last["index"] + 1))
    events = [e for f in frames for e in f.get("events", ())]
    phase = last.get("state")
    root = last.get("root")
    if root is None and (phase is None or question == "Q5"):
        # An observed phase event is current if every later frame was received.
        for frame in reversed(frames):
            if frame["index"] != last["index"] - (len(frames) - 1 - frames.index(frame)):
                break
            candidates = [e for e in frame.get("events", ()) if e["kind"] == "process"]
            if candidates:
                root = candidates[-1] if candidates[-1]["known"] else None
                break
    if question == "Q1":
        if phase:
            return phase
        return [root["process_state"] == "completed", root["event_id"]] if root else None
    if question == "Q2":
        if "events" not in last:
            return None
        ops = [e for e in last["events"] if e["kind"] == "operation"]
        return ops[-1:]
    if question == "Q5":
        return root
    if question == "Q3" and "count" in last:
        return last["count"]
    if not complete or not all("events" in f for f in frames):
        return None
    if question == "Q4":
        return [e for e in events if e["kind"] == "operation"]
    ids = [e["event_id"] for e in attachments(events)]
    return [len(ids), ids]


def main(source, output, task):
    records = read_observations(source)
    if any(e["kind"] == "gap" for e in records):
        raise ValueError("Declared source gap: protocol requires complete source observation coverage")
    if records[-1]["kind"] != "session_end":
        raise ValueError("Protocol requires a closed session")
    if not task:
        task = next(e["process_id"] for e in records
                    if e["kind"] == "process" and e["process_state"] == "started")
    frames = [{"index": i, "events": []}
              for i in range(math.ceil(records[-1]["observed_at_s"]) + 1)]
    for e in records:
        if e["kind"] == "operation" or (e["kind"] == "process" and e["process_id"] == task):
            frames[math.ceil(e["observed_at_s"])]["events"].append(e)
    root = None
    ids = []
    for frame in frames:
        for e in frame["events"]:
            if e["kind"] == "process":
                root = e if e["known"] else None
            elif e["action"] == "attach":
                ids.append(e["event_id"])
        frame.update(root=root, state=[root["process_state"] == "completed", root["event_id"]]
                     if root else None, count=[len(ids), ids.copy()])
    points = checkpoints(frames)
    rows = []
    for t, attach_gap, empty_gap in points:
        cutoff = [e for e in records if e["observed_at_s"] <= t]
        ops = [e for e in cutoff if e["kind"] == "operation"]
        roots = [e["event_id"] for e in attachments(ops)]
        phase = [e for e in cutoff if e["kind"] == "process" and e["process_id"] == task][-1]
        assert phase["known"]
        truth = dict(Q1=[phase["process_state"] == "completed", phase["event_id"]],
                     Q2=[e for e in ops if math.ceil(e["observed_at_s"]) == t][-1:],
                     Q3=[len(roots), roots], Q4=ops, Q5=phase, Q6=[len(roots), roots])
        for profile in PROFILES:
            missing = {"missing_attach": attach_gap, "missing_empty": empty_gap}.get(profile)
            for mode in MODES:
                for q in QUESTIONS:
                    fields = select_fields(mode, q, profile)
                    projected = [{"index": f["index"], **{k: f[k] for k in sorted(fields)}}
                                 for f in frames[:t + 1]]
                    delivered = [f for f in projected if f["index"] != missing]
                    if profile == "latest":
                        delivered = delivered[-1:]
                    # Predeclared answerability, using the protocol and section availability.
                    contiguous = profile == "full"
                    suffix = [f for f in delivered if missing is None or f["index"] > missing]
                    phase_visible = any(e["event_id"] == phase["event_id"]
                                        for f in suffix for e in f.get("events", ()))
                    possible = {
                        "Q1": "state" in fields or phase_visible,
                        "Q2": "events" in fields,
                        "Q3": "count" in fields or (contiguous and "events" in fields),
                        "Q4": contiguous and "events" in fields,
                        "Q5": "root" in fields or phase_visible,
                        "Q6": contiguous and "events" in fields,
                    }[q]
                    timings = []
                    for _ in range(3):
                        start = perf_counter_ns()
                        wire = encode(delivered)
                        split = perf_counter_ns()
                        actual = answer(q, wire)
                        timings.append((split - start, perf_counter_ns() - split))
                    status = ("hold" if actual is None and not possible else
                              "correct" if actual == truth[q] and possible else
                              "missed" if actual is None else "wrong")
                    rows.append(dict(mode=mode, q=q, profile=profile, t=t, status=status,
                                     bytes=len(wire), encode_us=median(x[0] for x in timings)/1000,
                                     receive_us=median(x[1] for x in timings)/1000))
    report = dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                  protocol_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  observations=len(records), intervals=len(frames), task=task, points=points,
                  questions=QUESTIONS, rows=rows,
                  passed=all(x["status"] in {"correct", "hold"} for x in rows))
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
    print("scope", len(records), len(frames), task, points, "passed", report["passed"])
    for mode in MODES:
        for profile in PROFILES:
            group = [x for x in rows if x["mode"] == mode and x["profile"] == profile]
            print(mode, profile, [sum(x["status"] == "correct" and x["q"] == q for x in group)
                                  for q in QUESTIONS], "holds", sum(x["status"] == "hold" for x in group),
                  "wrong", sum(x["status"] == "wrong" for x in group),
                  "mean bytes / encode us / receive us",
                  *(round(mean(x[k] for x in group), 1) for k in ("bytes", "encode_us", "receive_us")))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--task", help="SDK process ID declared before evaluation")
    args = parser.parse_args()
    main(args.observations, args.report, args.task)
