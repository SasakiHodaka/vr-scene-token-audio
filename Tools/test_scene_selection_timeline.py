"""Check request and observation revisions in the experimental selector."""

import argparse
import csv
from pathlib import Path

from compare_context_representations import HOLD, answer, statistics
from compare_scene_selection import Requirement, select
from unity_observation_pipeline import load_json


def run_timeline(case, reject_old=True):
    request = observation = None
    pending = []
    visible = {}
    completions = {}
    reasons = {}
    requests = {row["tick"]: row for row in case["requests"]}
    observations = {row["tick"]: row for row in case["observations"]}
    for tick in range(max(row["tick"] for row in case["checks"]) + 1):
        if tick in requests or tick in observations:
            request = requests.get(tick, request)
            observation = observations.get(tick, observation)
            visible.clear()
            reasons.clear()
            if request and observation:
                version = (request["tick"], observation["tick"])
                for use in request["uses"]:
                    query = use["query"]
                    remaining = request["deadline"] - tick
                    if remaining < 0:
                        reasons[query] = "deadline"
                        continue
                    requirement = Requirement(deadline=remaining, joining=request.get("joining", False), **use)
                    detail = observation["groups"].get(requirement.group)
                    if detail is None:
                        reasons[query] = "observation_missing"
                        continue
                    summary = statistics(requirement.group, detail)
                    representation, _ = select(requirement)
                    value = answer(detail, summary, query) if representation == "detail" else answer(None, summary, query)
                    if representation == "reference":
                        value = HOLD
                    if value != HOLD:
                        visible[query] = value
                        reasons[query] = "primary"
                    elif representation in ("reference", "summary_reference") and observation.get("available", True):
                        arrival = tick + observation.get("fetch_ticks", 1)
                        pending.append((arrival, version, query, answer(detail, summary, query)))
                        reasons[query] = "awaiting_reference"
                    else:
                        reasons[query] = "unavailable"
        for arrival, version, query, value in pending:
            if arrival != tick:
                continue
            current = (request["tick"], observation["tick"])
            active_queries = {use["query"] for use in request["uses"]}
            if query not in active_queries or tick > request["deadline"] or (reject_old and version != current):
                continue
            visible[query] = value
            reasons[query] = "reference"
        if request and tick >= request["deadline"]:
            for use in request["uses"]:
                if use["query"] not in visible and reasons.get(use["query"]) == "awaiting_reference":
                    reasons[use["query"]] = "deadline"
        completions[tick] = (dict(visible), dict(reasons))
    for check in case["checks"]:
        values, status = completions[check["tick"]]
        query = check["query"]
        actual = values.get(query, HOLD)
        yield dict(case=case["id"], tick=check["tick"], query=query,
                   revision_check=int(reject_old), expected=check["expected"], actual=actual,
                   reason=status.get(query, "no_request_or_observation"),
                   correct=int(actual == check["expected"]),
                   false_assertion=int(actual != HOLD and actual != check["expected"]),
                   adequate_hold=int(actual == check["expected"] == HOLD))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cases = load_json(args.fixture.read_bytes())
    rows = [row for case in cases for revised in (False, True) for row in run_timeline(case, revised)]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(cases)} authored timelines, {len(rows)} checks")


if __name__ == "__main__":
    main()
