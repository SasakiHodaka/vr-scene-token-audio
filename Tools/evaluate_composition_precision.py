"""Compare precision- and cost-constrained local composition with frozen baselines."""
import argparse
import csv
import hashlib
from pathlib import Path

from audit_frozen_composition import receiver
from compare_composition_contract import HOLD, build_envelope, pipeline, select
from compare_scene_selection import pack_frames, synthetic_observation
from unity_observation_pipeline import encode, load_json

CANDIDATES = {
    "detail": ("detail", "complete"),
    "summary": ("summary", "complete"),
    "reference": ("reference", "demand"),
    "hybrid": ("summary_reference", "demand"),
}


def candidates(token, request):
    selected, _, _ = select(request)
    defaults = {"locate": "numeric", "recover": "category", "handoff": "category", "support": "category"}
    precision = request.get("precision", defaults[request["purpose"]])
    if precision not in ("direction", "category", "numeric", "history"):
        raise ValueError("Unknown precision requirement")
    fields = token["events"][0]["bundle"]
    reference_ready = (
        request.get("reference_ready") is True
        and request["reference_budget"] <= request["deadline"]
        and not (request["root_required"] or request["joining"])
    )
    for name, (representation, delivery) in {**CANDIDATES, "full": CANDIDATES["detail"]}.items():
        names = tuple(fields) if name == "full" else selected
        envelope, record = build_envelope(token, request, names, representation, delivery)
        missing = not set(selected) <= (set(names) & fields.keys())
        summary_sufficient = precision in ("direction", "category")
        reason = ("required-information-missing" if missing else
                  "history-not-in-snapshot" if precision == "history" else
                  "numeric-precision-required" if name == "summary" and not summary_sufficient else
                  "reference-not-admissible" if delivery == "demand" and not reference_ready else "")
        initial = len(encode(envelope))
        fetch_cost = 0
        if delivery == "demand":
            fetch_cost = len(encode({"reference": envelope["reference"], "stamp": envelope["stamp"]})) + len(record)
        yield name, (names, representation, delivery), initial, fetch_cost, reason


def run(source, label):
    for case in source["cases"]:
        request = {**source["defaults"], **case["request"]}
        token = pack_frames([synthetic_observation(case["id"], case["facts"])], {})[0]
        plans = list(candidates(token, request))
        feasible = [plan for plan in plans if not plan[-1]]
        chosen = min(feasible, key=lambda plan: (plan[2] + plan[3], plan[3])) if feasible else None
        for name, selection, initial, extra, reason in plans:
            yield "candidates", dict(suite=label, case=case["id"], candidate=name,
                                     feasible=int(not reason), reason=reason,
                                     initial_bytes=initial, possible_fetch_bytes=extra,
                                     upper_json_bytes=initial + extra,
                                     chosen=int(chosen is not None and chosen[0] == name))
        for variant, expected in case["expected"].items():
            options = [("full", None), ("trace_A", None), ("contract", None),
                       ("improved", chosen[1] if chosen else None)]
            options.extend(("forced_" + plan[0], plan[1]) for plan in plans if plan[0] != "full")
            for mode, selection in options:
                audit = {}
                if mode == "improved" and chosen is None:
                    value, count, rooted, initial, extra, us = HOLD, 0, False, 0, 0, 0
                    audit.update(primary_envelope_bytes=0, inline_bytes=0, reference_bytes=0,
                                 request_bytes=0, response_bytes=0, simulated_decision_ticks=0)
                else:
                    value, count, rooted, initial, extra, us = pipeline(
                        token, request, variant, mode, case["fetch"], receiver=receiver, audit=audit,
                        selection=selection)
                yield "results", dict(suite=label, case=case["id"], receiver=variant, mode=mode,
                                      selected=chosen[0] if mode == "improved" and chosen else "",
                                      expected=expected, actual=value, correct=int(value == expected),
                                      hold=int(value == HOLD), false_assertion=int(value != HOLD and value != expected),
                                      resolved_root=int(rooted), fields=count, total_bytes=initial+extra,
                                      processing_us=round(us, 3), **audit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    fixture_dir = Path("docs/fixtures")
    sources = {
        "regression-13": fixture_dir / "composition-contract-cases.json",
        "regression-10": fixture_dir / "composition-frozen-holdout.json",
        "new-3": fixture_dir / "composition-precision-cases.json",
    }
    baseline_dir = Path("Evaluation/composition-frozen-v1")
    args.output.mkdir(parents=True)
    inputs = [*sources.values(), *(baseline_dir / name for name in
              ("baseline.json", "heldout.csv", "cost-breakdown.csv", "independent-review-submission.zip"))]
    (args.output / "inputs-sha256.json").write_bytes(encode({
        path.as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs
    }))
    tables = {"candidates": [], "results": []}
    for label, path in sources.items():
        for group, row in run(load_json(path.read_bytes()), label):
            tables[group].append(row)
    for name, rows in tables.items():
        with (args.output / (name + ".csv")).open("x", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, rows[0])
            writer.writeheader()
            writer.writerows(rows)
    for label in sources:
        for mode in ("full", "trace_A", "contract", "improved"):
            rows = [row for row in tables["results"] if row["suite"] == label and row["mode"] == mode]
            print(label, mode, len(rows), {key: sum(row[key] for row in rows)
                  for key in ("correct", "hold", "false_assertion", "resolved_root", "fields", "total_bytes")})


if __name__ == "__main__":
    main()

