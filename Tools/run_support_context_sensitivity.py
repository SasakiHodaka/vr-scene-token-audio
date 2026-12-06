"""Audit saved trials and compare support/representation under changed assumptions."""

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
from random import Random
from statistics import mean, quantiles

from run_support_context_simulation import EXPERTS, LEARNERS, TASKS, trial

EXTRA = {
    "sensor_setup": ("power-isolated", "sensor-port", 0.12, [0.0, 0.1, 0.0]),
    "inspection": ("fixture-verified", "inspection-gauge", 0.18, [0.4, 0.0, 0.2]),
}


def audit(path):
    totals = defaultdict(Counter)
    with path.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            if (row["policy"], row["relation_missing"], row["learning"], row["stage"]) != (
                "adaptive", "0", "1", "practice",
            ):
                continue
            count = totals[row["profile"]]
            count["rows"] += 1
            for key in ("bytes", "correct_action", "context_correct", "context_total", "traceable"):
                count[key] += int(row[key])
            count["utf8_bytes_mismatch"] += len(row["payload"].encode()) != int(row["bytes"])
    return totals


def experiment(seeds):
    for domain, tasks in (("drone", TASKS), ("equipment", EXTRA)):
        for seed, learner, expert, task, shift, model in product(
            range(seeds), LEARNERS, EXPERTS, tasks, (-0.15, 0, 0.15),
            ("none", "original", "practice_only", "instruction"),
        ):
            for profile, policy in (
                ("C4", "adaptive"), ("C5", "adaptive"), ("adaptive_context", "adaptive"),
                ("C4", "trend_escalation"), ("C5", "trend_escalation"),
                ("adaptive_context", "trend_escalation"), ("C4", "no_support"),
                ("C4", "always_explain"), ("C4", "always_hint"),
            ):
                rows = trial(seed, learner, expert, task, profile, policy, False, int(model != "none"),
                             persona_shift=shift, growth_model=model, tasks=tasks)
                for row in rows:
                    row.pop("payload")
                    row["domain"], row["persona_shift"], row["growth_model"] = domain, shift, model
                    yield row


def contrasts(groups, seeds):
    comparisons = (
        ("C5", "adaptive", "C4", "adaptive", "correct_action"),
        ("adaptive_context", "adaptive", "C4", "adaptive", "bytes"),
        ("adaptive_context", "adaptive", "C4", "adaptive", "correct_action"),
        ("C5", "trend_escalation", "C4", "trend_escalation", "correct_action"),
        ("adaptive_context", "trend_escalation", "C5", "trend_escalation", "correct_action"),
        ("C4", "adaptive", "C4", "no_support", "independent"),
        ("C4", "adaptive", "C4", "always_explain", "independent"),
        ("C4", "adaptive", "C4", "always_hint", "independent"),
    )
    rng = Random(814)
    indices = [[rng.randrange(seeds) for _ in range(seeds)] for _ in range(1000)]
    for domain, model, shift, pair in product(
        ("drone", "equipment"), ("none", "original", "practice_only", "instruction"),
        (-0.15, 0, 0.15), comparisons,
    ):
        left, left_rule, right, right_rule, metric = pair
        stages = ("post", "transfer") if metric == "independent" else ("practice",)
        for stage in stages:
            deltas = []
            for seed in range(seeds):
                a = groups[(domain, model, shift, seed, left, left_rule, stage)]
                b = groups[(domain, model, shift, seed, right, right_rule, stage)]
                deltas.append(a[metric] / a["rows"] - b[metric] / b["rows"])
            scale = 1 if metric == "bytes" else 100
            limits = quantiles([mean(deltas[i] for i in sample) * scale for sample in indices], n=100)
            yield dict(domain=domain, growth_model=model, persona_shift=shift, stage=stage,
                       left=f"{left}/{left_rule}", right=f"{right}/{right_rule}", metric=metric,
                       unit="bytes" if scale == 1 else "percentage_points", delta=mean(deltas)*scale,
                       ci95_low=limits[1], ci95_high=limits[97], independent_seeds=seeds)


def write_csv(path, rows):
    rows = iter(rows)
    first = next(rows)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, first)
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seeds", type=int, default=30)
    args = parser.parse_args()
    if args.seeds < 2:
        parser.error("--seeds must be at least 2")
    args.output.mkdir(parents=True, exist_ok=True)
    baseline = audit(args.baseline)
    (args.output / "baseline-audit.json").write_text(json.dumps(baseline, indent=2), encoding="utf-8")
    groups, trajectory = defaultdict(Counter), defaultdict(Counter)
    metrics = ("correct_action", "bytes", "independent", "success", "error", "stuck_seconds",
               "retry", "asked", "autonomous_check", "strength", "context_correct", "traceable")

    def record():
        for row in experiment(args.seeds):
            key = tuple(row[name] for name in ("domain", "growth_model", "persona_shift", "seed",
                                               "profile", "policy", "stage"))
            detail = tuple(row[name] for name in ("domain", "growth_model", "persona_shift", "learner",
                                                  "task", "profile", "policy", "attempt"))
            counts = {"rows": 1, **{name: row[name] for name in metrics}}
            groups[key].update(counts)
            trajectory[detail].update(counts)
            yield row

    write_csv(args.output / "trials.csv", record())
    dimensions = ("domain", "growth_model", "persona_shift", "learner", "task", "profile", "policy", "attempt")
    write_csv(args.output / "trajectory.csv",
              (dict(zip(dimensions, key), **values) for key, values in trajectory.items()))
    write_csv(args.output / "paired-contrasts.csv", contrasts(groups, args.seeds))
    metadata = {"seeds": list(range(args.seeds)), "synthetic": True,
                "rows": sum(group["rows"] for group in groups.values()),
                "source_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in
                                  (Path(__file__), Path(__file__).with_name("run_support_context_simulation.py"))}}
    (args.output / "run.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(metadata["rows"], "sensitivity attempts")


if __name__ == "__main__":
    main()
