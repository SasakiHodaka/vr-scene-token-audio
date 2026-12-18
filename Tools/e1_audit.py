"""Audit a complete E1 trial set and summarize an optional fresh local probe."""
import json
import sys
from collections import Counter
from pathlib import Path

import e1_pc as pc


def check(condition, name):
    if not condition:
        raise ValueError(name)


def audit(folder, probe=None):
    result = json.loads((folder / "results.json").read_text(encoding="utf8"))
    trials = result["trials"]
    check(len(trials) == 64, "trial count")
    totals = {p: Counter() for p in pc.PROFILES}
    rules = Counter()
    positives = Counter()
    expected = {}
    for i, trial in enumerate(trials):
        name = trial["name"]
        check(name == f"pc{i:03}", name)
        rows = pc.study.read_observations(folder / (name + ".jsonl"))
        check(rows == pc.replay(name, trial["commands"]), name)
        check(len(set(r["event_id"] for r in rows)) == len(rows), "duplicate id")
        check(all(r["session_id"] == name for r in rows), "session")
        check(all(b["sequence"] == a["sequence"] + 1 and b["observed_at_s"] >= a["observed_at_s"]
                  for a, b in zip(rows, rows[1:])), "ordering")
        packet = pc.study.produce(rows, {})
        rejected = [r["event_id"] for r in rows if r.get("action") == "attachment_rejected"]
        expected[name] = "yes" if rejected else "no"
        for profile in pc.PROFILES:
            data = pc.study.project(rows, packet, profile)
            raw = pc.study.encode(data)
            answers = pc.answers(json.loads(raw))
            check(answers == trial["profiles"][profile]["answers"], name)
            totals[profile]["bytes"] += len(raw)
            for group, fields in trial["truth"].items():
                for key, count in pc.score(answers, fields).items():
                    totals[profile][group + "_" + key] += count
            if profile == "summary":
                check(data["history"]["rejected"] == rejected, "incorrect evidence")
                rules[expected[name]] += 1
        for task in ("stall_proxy", "unexpected_target"):
            positives[task] += trial["forecast"][task]["positive"]
    check(totals == result["totals"], "aggregate mismatch")
    report = dict(trials=len(trials), totals=totals, rejection_ids_verified=rules, positives=positives)
    if probe:
        records = [json.loads(line) for line in probe.read_text(encoding="utf8").splitlines()]
        names = {r["trial"] for r in records}
        modes = ("summary", "focused", "state")
        check(len(records) == 24 and Counter(expected[n] for n in names) == {"yes":4, "no":4},
              "unbalanced probe")
        check({(r["trial"], r["mode"]) for r in records} == {(n,m) for n in names for m in modes},
              "missing probe condition")
        stats = {m: Counter() for m in modes}
        for r in records:
            mode = r["mode"]
            truth = "unknown" if mode == "state" else expected[r["trial"]]
            response = r["response"]
            check(not response["cached"] and r["expected"] == truth, "invalid probe")
            stats[mode][truth + "_" + response["answer"]["answer"]] += 1
            stats[mode]["input_tokens"] += response["input_tokens"]
        report["probe"] = stats
    return report


if __name__ == "__main__":
    print(json.dumps(audit(*(Path(p) for p in sys.argv[1:])), indent=2))
