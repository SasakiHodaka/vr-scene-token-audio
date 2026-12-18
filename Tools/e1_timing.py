"""Time projection through answer extraction on the same saved E1 observations."""
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns

import e1_pc as pc


def measure(folder):
    reference = json.loads((folder / "results.json").read_bytes())
    profiles = pc.PROFILES
    samples = {key: [] for key in profiles}
    for i, trial in enumerate(reference["trials"]):
        rows = [json.loads(line) for line in (folder / (trial["name"] + ".jsonl")).read_bytes().splitlines()]
        packet = pc.study.produce(rows, {})
        # One warm-up, then rotate first position evenly within each trial.
        for turn in range(-1, len(profiles)):
            offset = (i + turn) % len(profiles)
            for key in profiles[offset:] + profiles[:offset]:
                start = perf_counter_ns()
                raw = pc.study.encode(pc.study.project(rows, packet, key))
                answers = pc.answers(json.loads(raw))
                elapsed = perf_counter_ns() - start
                expected = trial["profiles"][key]
                if len(raw) != expected["scores"]["bytes"] or pc.score(answers, expected["answers"]) != {"correct": len(answers)}:
                    raise ValueError(f"Replay mismatch: {trial['name']} {key}")
                if turn >= 0:
                    samples[key].append(elapsed)
    return {key: dict(median_us=median(values)/1000, samples_ns=values)
            for key, values in samples.items()}


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    result = measure(folder)
    with (folder / "timing.json").open("x", encoding="utf8") as output:
        json.dump(result, output)
    for key, entry in result.items():
        print(key, len(entry["samples_ns"]), entry["median_us"], "us")
