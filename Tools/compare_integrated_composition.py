"""Compare joint publication and representation policies on recorded task events."""
import argparse
from bisect import bisect_left
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from compare_publication_schedules import sample_frames
from unity_observation_pipeline import encode, read_observations

POLICIES = (
    ("periodic-250ms", .25, set()),
    ("periodic-500ms", .5, set()),
    ("periodic-1s", 1., set()),
    ("periodic-2s", 2., set()),
    ("event-only", None, set()),
    ("1s+process", 1., {"process"}),
    ("1s+process+attach", 1., {"process", "attach"}),
)

REQUIREMENTS = {
    "progress-and-count": {"process_ms": 250, "operation_ms": 1000, "history": False},
    "fast-audit": {"process_ms": 250, "operation_ms": 250, "history": True},
    "progress-and-audit": {"process_ms": 250, "operation_ms": 1000, "history": True},
    "fast-attachment-and-audit": {"process_ms": 250, "operation_ms": 1000, "attach_ms": 250, "history": True},
    "looser-audit": {"process_ms": 1000, "operation_ms": 2000, "history": True},
}


def windows(events, end, step, triggers):
    frames = sample_frames(events, end, step)
    if not triggers:
        return frames
    boundaries = sorted({f["at_s"] for f in frames} | {
        e["observed_at_s"] for e in events if
        e["kind"] in triggers or (e["kind"] == "operation" and e["action"] in triggers)
    })
    frames = [{"index": i, "at_s": t, "events": []} for i,t in enumerate(boundaries)]
    for event in events:
        frames[bisect_left(boundaries, event["observed_at_s"])]["events"].append(event)
    return frames


def snapshot(state, count, events):
    for e in events:
        if e["kind"] == "process":
            state[e["process_id"]] = [e["process_state"] if e["known"] else None, e["event_id"]]
        elif e["action"] == "attach":
            count += 1
    return count


def encode_and_restore(frames, form):
    expected_states, wires, restored_history = [], [], []
    state, count = {}, 0
    for f in frames:
        count = snapshot(state, count, f["events"])
        expected_states.append((state.copy(), count))
        body = f if form=="history" else {"index": f["index"], "at_s": f["at_s"],
                                          "process_states": state, "attachment_count": count}
        wires.append(encode(body))
    decoded_states = []
    state, count = {}, 0
    for wire in wires:
        f = json.loads(wire)
        if form=="history":
            count = snapshot(state, count, f["events"])
            restored_history.extend(f["events"])
        else:
            state, count = f["process_states"], f["attachment_count"]
        decoded_states.append((state.copy(), count))
    if decoded_states != expected_states:
        raise ValueError("Decoded answers differ from the scheduled states")
    return wires, restored_history


def rejection(row, need):
    reasons = []
    if row["process_max_wait_ms"] > need["process_ms"] + 1e-6:
        reasons.append("process-deadline")
    if row["operation_max_wait_ms"] > need["operation_ms"] + 1e-6:
        reasons.append("operation-deadline")
    if "attach_ms" in need and row["attach_max_wait_ms"] > need["attach_ms"] + 1e-6:
        reasons.append("attachment-deadline")
    if need["history"] and row["form"] != "history":
        reasons.append("source-event-history-required")
    return reasons


def frontier(rows, metrics):
    """All nondominated candidates, with equal vectors retained."""
    def dominates(a,b):
        return all(a[m]<=b[m] for m in metrics) and any(a[m]<b[m] for m in metrics)
    return sorted(r["id"] for r in rows if not any(dominates(other,r) for other in rows))


def analyze(records):
    if records[-1]["kind"]!="session_end" or any(e["kind"]=="gap" for e in records):
        raise ValueError("Use a closed gap-free observation session")
    end = records[-1]["observed_at_s"]
    events = [e for e in records if e["kind"] in ("operation", "process")]
    if not {"operation","process"} <= {e["kind"] for e in events}:
        raise ValueError("Both kinds of task observations are needed")
    rows = []
    for name,step,triggers in POLICIES:
        frames = windows(events,end,step,triggers)
        wait = {"process": [], "operation": [], "attach": []}
        for frame in frames:
            for e in frame["events"]:
                age = (frame["at_s"]-e["observed_at_s"])*1000
                wait[e["kind"]].append(age)
                if e["kind"] == "operation" and e["action"] == "attach":
                    wait["attach"].append(age)
        for form in ("history","snapshot"):
            times = []
            for _ in range(9):
                start = perf_counter_ns()
                planned = windows(events,end,step,triggers)
                wires, restored = encode_and_restore(planned,form)
                times.append((perf_counter_ns()-start)/1e6)
            if form=="history" and restored!=events:
                raise ValueError("Lost or reordered observation")
            rows.append(dict(id=f"{name}/{form}",schedule=name,form=form,frames=len(frames),
                             frequency_hz=len(frames)/end,json_bytes=sum(map(len,wires)),
                             process_max_wait_ms=round(max(wait["process"]),6),
                             operation_max_wait_ms=round(max(wait["operation"]),6),
                             attach_max_wait_ms=round(max(wait["attach"],default=0),6),
                             local_ms_median=median(times), additional_fetch_bytes=0))
    decisions = {}
    metrics = ("json_bytes","frames","process_max_wait_ms","operation_max_wait_ms")
    for name,need in REQUIREMENTS.items():
        reasons = {r["id"]:rejection(r,need) for r in rows}
        feasible = [r for r in rows if not reasons[r["id"]]]
        objectives = metrics+(("attach_max_wait_ms",) if "attach_ms" in need else ())
        # A conventional exhaustive search uses the same candidate costs and limits.
        generic = []
        for candidate in sorted(feasible, key=lambda r: tuple(r[k] for k in objectives)):
            target = tuple(candidate[k] for k in objectives)
            if not any(tuple(row[k] for k in objectives)!=target and
                       all(row[k] <= candidate[k] for k in objectives) for row in generic):
                generic.append(candidate)
        pareto = frontier(feasible,objectives)
        if pareto != sorted(row["id"] for row in generic):
            raise ValueError("The paired generic Pareto search disagreed")
        decisions[name] = {"requirement":need,"eligible":[r["id"] for r in feasible],
                           "rejected":{k:v for k,v in reasons.items() if v},
                           "pareto":pareto, "generic_pareto_matches":True,
                           "pareto_with_cpu_observed":frontier(feasible,objectives+("local_ms_median",))}
    return {"events":len(events),"scope":"offline; complete delivery; snapshot counts without independent root audit",
            "candidates":rows,"decisions":decisions}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    result=analyze(read_observations(args.source))
    result["source_sha256"]=sha256(args.source.read_bytes()).hexdigest()
    with args.output.open("xb") as stream:
        stream.write(encode(result))
    for r in result["candidates"]:
        print(r["id"],r["frames"],r["json_bytes"],r["process_max_wait_ms"],
              r["operation_max_wait_ms"],round(r["local_ms_median"],3))
    for name,decision in result["decisions"].items():
        print(name,"eligible",len(decision["eligible"]),"pareto",decision["pareto"])
