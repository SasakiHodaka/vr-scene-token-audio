"""Compare deterministic publication schedules on one closed Unity observation session."""
import argparse
from bisect import bisect_left
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from unity_observation_pipeline import encode, read_observations


def sample_frames(events, end, step):
    if step is None:
        boundaries = sorted({0.0, end, *(e["observed_at_s"] for e in events)})
    else:
        boundaries = [i * step for i in range(math.ceil(end / step))]
        boundaries.append(end)
    frames = [{"index": i, "at_s": t, "events": []} for i,t in enumerate(boundaries)]
    for event in events:
        frames[bisect_left(boundaries, event["observed_at_s"])]["events"].append(event)
    return frames


def analyze(records):
    if records[-1]["kind"] != "session_end" or any(e["kind"]=="gap" for e in records):
        raise ValueError("Use a closed observation session without declared source gaps")
    end = records[-1]["observed_at_s"]
    events = [e for e in records if e["kind"] in ("operation", "process")]
    if not events:
        raise ValueError("No operation or process observations")
    rows = []
    for step in (0.25, 0.5, 1.0, 2.0, None):
        elapsed = []
        for _ in range(9):
            start = perf_counter_ns()
            frames = sample_frames(events, end, step)
            wires = [encode(f) for f in frames]
            received = [e for wire in wires for e in json.loads(wire)["events"]]
            assert received == events
            elapsed.append((perf_counter_ns()-start)/1e6)
        waits = sorted(max(0, f["at_s"]-e["observed_at_s"])
                       for f in frames for e in f["events"])
        counts = Counter(e["action"] for e in received if e["kind"] == "operation")
        rows.append(dict(interval_s=step, frames=len(frames), nonempty=sum(bool(f["events"]) for f in frames),
                         json_bytes=sum(map(len,wires)), median_wait_ms=median(waits)*1000,
                         p95_wait_ms=waits[math.ceil(len(waits)*.95)-1]*1000,
                         max_wait_ms=waits[-1]*1000,
                         within_250ms=sum(w<=.250000001 for w in waits),
                         within_1s=sum(w<=1.000000001 for w in waits),
                         operation_counts=dict(counts), projection_replay_ms_median=median(elapsed)))
    return {"scope":"operation and process records only; complete delivery; no wall-clock delay",
            "observations":len(records), "projected_events":len(events), "duration_s":end, "rows":rows}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    result=analyze(read_observations(args.source))
    result["source_sha256"]=sha256(args.source.read_bytes()).hexdigest()
    with args.output.open("xb") as stream:
        stream.write(encode(result))
    for row in result["rows"]:
        print(row)
