"""Plot existing synthetic trial aggregates; does not run new simulations."""

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path


POLICIES = {"no_support": "No support", "always_explain": "Direct answers",
            "always_hint": "Hints", "adaptive": "Fading support"}


def read_totals(path):
    totals = defaultdict(Counter)
    fields = ("rows", "independent", "stuck_seconds", "error", "asked", "autonomous_check", "strength")
    with path.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            if (row["domain"], row["growth_model"], row["persona_shift"], row["profile"]) != (
                "drone", "original", "0", "C4",
            ) or row["policy"] not in POLICIES:
                continue
            key = row["learner"], row["policy"], int(row["attempt"])
            totals[key].update({k: int(row[k]) for k in fields})
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    totals = read_totals(args.input)
    args.output.mkdir(parents=True, exist_ok=True)
    for learner in sorted({key[0] for key in totals}):
        metrics = (
            ("independent", "rows", "Independent success (%)", 100),
            ("stuck_seconds", "rows", "Mean simulated stuck time (s)", 1),
            ("error", "rows", "Attempts with error (%)", 100),
            ("asked", "rows", "Attempts with question (%)", 100),
            ("autonomous_check", "error", "Self-check among errors (%)", 100),
            ("strength", "rows", "Mean support strength (0–4)", 1),
        )
        figure, axes = plt.subplots(3, 2, figsize=(12, 9), layout="constrained")
        figure.suptitle(f"Synthetic drone practice — {learner.replace('_', ' ')}")
        for axis, (field, denominator, title, scale) in zip(axes.flat, metrics):
            for policy, label in POLICIES.items():
                rows = [totals[(learner, policy, i)] for i in range(7)]
                values = [scale * row[field] / row[denominator] if row[denominator] else float("nan") for row in rows]
                axis.plot(range(7), values, marker="o", label=label)
            axis.set_title(title)
            axis.set_xticks(range(7), ["Pre", "1", "2", "3", "4", "Post", "Transfer"])
            axis.grid(axis="y", alpha=0.25)
            axis.set_ylim(bottom=0)
        axes[0, 0].legend(fontsize=8)
        figure.savefig(args.output / f"{learner}.png", dpi=170)
        plt.close(figure)


if __name__ == "__main__":
    main()
