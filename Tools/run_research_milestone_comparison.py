"""Measure cache reuse under an interrupted workload and separate generation from sending."""

import argparse
from collections import defaultdict
from decimal import Decimal, ROUND_CEILING
import gzip
from hashlib import sha256
from pathlib import Path

from compare_integrated_composition import encode_and_restore, windows
from compare_remote_scene_queries import evaluate
from unity_observation_pipeline import encode, load_json, read_observations


FIXTURES = Path(__file__).resolve().parents[1] / "docs/fixtures/unity-observation-v1"


def interrupted(workload, plan):
    source = {item["id"]: item for item in workload["requests"]}
    requests, expected = [], {}
    for i, (purpose, connected, recipient) in enumerate(plan, 1):
        item = source[purpose]
        key = f"{i:02d}-{purpose}"
        requests.append({**item, "id": key, "recipient": recipient, "connected": connected})
        expected[key] = workload["expected"][purpose]
    return {"requests": requests, "expected": expected}


def period_grid(records):
    end = records[-1]["observed_at_s"]
    events = [event for event in records if event["kind"] in {"operation", "process"}]
    rows = []
    for generation in (.25, .5, 1.0, 2.0):
        frames = windows(events, end, generation, set())
        wires, restored = encode_and_restore(frames, "history")
        if restored != events:
            raise ValueError("Generated windows did not restore the operation and process observations")
        for period in (.25, .5, 1.0, 2.0):
            batches, waits = defaultdict(list), defaultdict(list)
            step = Decimal(str(period))
            for frame, wire in zip(frames, wires, strict=True):
                close = Decimal(str(frame["at_s"]))
                dispatch = min(Decimal(str(end)), (close / step).to_integral_value(rounding=ROUND_CEILING) * step)
                batches[dispatch].append(load_json(wire))
                for event in frame["events"]:
                    waits[event["kind"]].append(float(dispatch) - event["observed_at_s"])
            payloads = [encode(batch) for batch in batches.values()]
            decoded = [row for payload in payloads for row in load_json(payload)]
            if decoded != frames:
                raise ValueError("Dispatch batches did not restore generated windows")
            rows.append({"generation_s": generation, "dispatch_s": period, "frames": len(frames),
                         "batches": len(batches), "body_bytes": sum(map(len, payloads)),
                         "gzip_body_bytes": sum(len(gzip.compress(data, compresslevel=6, mtime=0)) for data in payloads),
                         "max_wait_ms": {kind: 1000 * max(times) for kind, times in waits.items()}})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("drone", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    panel = FIXTURES / "panel-holdout"
    # Order and connectivity are fixed independently of the expected answers.
    configurations = {
        "drone": (args.drone, FIXTURES / "automation-config.json", FIXTURES / "dynamic-purpose-requests.json",
                  ("inspect-mid-position", "review-mid-progress", "inspect-final-position", "audit-final-history")),
        "panel": (panel / "observations.jsonl", panel / "config.json", panel / "workload.json",
                  ("position", "orientation", "new-rail-port", "reattachment")),
    }
    report = {}
    for name, (source, config, fixture, (first, switch, update, history)) in configurations.items():
        plan = [(first, True, "A"), (first, False, "A"), (switch, False, "A"), (switch, False, "B"),
                (update, False, "A"), (update, True, "A"), (history, False, "A"),
                (history, True, "A"), (switch, True, "B"), (switch, False, "B")]
        records = read_observations(source)
        workload = interrupted(load_json(fixture.read_bytes()), plan)
        options = load_json(config.read_bytes())
        report[name] = {"inputs": {str(path): sha256(path.read_bytes()).hexdigest() for path in (source, config, fixture)},
                        "workload": workload,
                        "http": [evaluate(records, options, workload, mode, local_index=True) for mode in (False, True)],
                        "schedule": period_grid(records)}
    with args.output.open("xb") as stream:
        stream.write(encode(report))


if __name__ == "__main__":
    main()
