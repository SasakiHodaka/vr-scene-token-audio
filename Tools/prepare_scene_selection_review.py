"""Export requests for independent review, with answer keys in a separate file."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

from unity_observation_pipeline import encode, load_json, read_observations

IDENTITY_FIELDS = {"session_id", "clock_id", "event_id", "source_event_id", "observed_at_s", "physical_event_at_s"}


def capture_fingerprint(rows):
    return hashlib.sha256(encode([{key: value for key, value in row.items() if key not in IDENTITY_FIELDS}
                                  for row in rows])).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("static_cases", type=Path)
    parser.add_argument("timeline_cases", type=Path)
    parser.add_argument("results", type=Path, help="Directory with matched and timeline CSVs")
    parser.add_argument("--design-observations", type=Path)
    args = parser.parse_args()
    observations = read_observations(args.observations)
    if args.design_observations:
        design = read_observations(args.design_observations)
        before, after = capture_fingerprint(design), capture_fingerprint(observations)
        overlap = dict(design_records=len(design), evaluation_records=len(observations),
                       design_sha256=before, evaluation_sha256=after, same_semantic_sequence=before == after,
                       ignored_fields=sorted(IDENTITY_FIELDS))
        (args.results / "capture-overlap.json").write_text(json.dumps(overlap, indent=2), encoding="utf-8")
    static = load_json(args.static_cases.read_bytes())
    timeline = load_json(args.timeline_cases.read_bytes())
    cases = {item["id"]: item for item in static["cases"]}
    trajectories = {item["id"]: item for item in timeline}
    review, key = [], []

    def add(row, variant, inputs):
        identity = f"{row['case']}/{variant}/{row.get('tick', '')}/{row.get('query', '')}"
        review_id = hashlib.sha256(identity.encode()).hexdigest()[:16]
        review.append(dict(review_id=review_id, candidate=row["actual"], **inputs))
        key.append(dict(review_id=review_id, case=row["case"], variant=variant, expected=row["expected"]))

    with (args.results / "selection-matched.csv").open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            if row["condition"] != "C6":
                continue
            case = cases[row["case"]]
            data = ([event for event in observations if event["observed_at_s"] <= case["cutoff"]]
                    if case["source"] == "unity_saved" else static["synthetic"][case["bundle"]])
            add(row, row["condition"], dict(source=case["source"], observations=data,
                     request=case["request"], cutoff=case.get("cutoff"),
                     reference_available=case.get("reference_available", True),
                     reference_tick=case.get("reference_tick", 1)))
    with (args.results / "selection-timelines.csv").open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            case = trajectories[row["case"]]
            tick = int(row["tick"])
            add(row, row["revision_check"], dict(source="synthetic_timeline", tick=tick, query=row["query"],
                     observations=[x for x in case["observations"] if x["tick"] <= tick],
                     requests=[x for x in case["requests"] if x["tick"] <= tick]))
    review.sort(key=lambda item: item["review_id"])
    with (args.results / "independent-review.jsonl").open("w", encoding="utf-8", newline="\n") as output:
        for row in review:
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
    with (args.results / "independent-key.json").open("w", encoding="utf-8") as output:
        json.dump(key, output, ensure_ascii=False, indent=2)
    with (args.results / "independent-response.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(("review_id", "annotator", "expected_value", "candidate_correct",
                         "hold_appropriate", "evidence_ids", "uncertainty", "notes"))
        writer.writerows([row["review_id"]] for row in review)
    print(f"{len(review)} candidate judgments prepared for independent review")


if __name__ == "__main__":
    main()
