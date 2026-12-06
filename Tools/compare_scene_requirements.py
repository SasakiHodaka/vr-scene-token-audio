"""Run fixed receiver-side contrasts for the six research scenarios."""

import argparse
import csv
from pathlib import Path

from unity_observation_pipeline import load_json


def answer(scene, facts):
    if scene == "S1":
        return [facts["part"], facts["position"]]
    if scene == "S2":
        return "ready" if facts["prerequisite"] and facts["complete"] else "wait"
    if scene == "S3":
        if "consecutive_failures" in facts:
            return "ask_cause" if facts["consecutive_failures"] >= 2 else "hint"
        return "ask_cause" if facts["failure_history"][-2:] == [True, True] else "hint"
    if scene == "S4":
        level, previous_success = facts["level"], facts["prior_independent_success"]
        return "watch" if level == "experienced" and previous_success else "prompt"
    if scene == "S5":
        return "relay" if facts["urgent"] else "normal"
    if scene == "S6":
        return [facts["assignee"], facts["prerequisite"]]
    raise ValueError(f"Unknown scenario: {scene}")


def run(cases):
    for case in cases:
        variants = [(key, "omit" if key else "full") for key in (None, *case["facts"])]
        if case["scene"] == "S3":
            variants.append((None, "history_summary"))
        for omitted, variant in variants:
            facts = {key: value for key, value in case["facts"].items()
                     if key != omitted and case.get("arrival", {}).get(key, 0) <= case["deadline"]}
            if variant == "history_summary" and "failure_history" in facts:
                count = 0
                for failed in reversed(facts.pop("failure_history")):
                    if not failed:
                        break
                    count += 1
                facts["consecutive_failures"] = count
            try:
                actual = answer(case["scene"], facts)
            except KeyError:
                actual = "hold"
            yield dict(case=case["id"], scene=case["scene"], variant=variant, omitted=omitted or "",
                       deadline=case["deadline"], reference=case["expected"], actual=actual,
                       correct=int(actual == case["expected"]),
                       false_assertion=int(actual != "hold" and actual != case["expected"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cases = load_json(args.cases.read_bytes())
    rows = list(run(cases))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(cases)} authored cases, {len(rows)} comparisons")


if __name__ == "__main__":
    main()
