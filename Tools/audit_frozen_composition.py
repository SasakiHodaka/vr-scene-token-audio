"""Evaluate the frozen composition table on separate cases and audit exact JSON costs."""
import argparse
import csv
import hashlib
from pathlib import Path

from compare_composition_contract import HOLD, TABLE, judge, pipeline
from compare_scene_selection import pack_frames, synthetic_observation
from unity_observation_pipeline import encode, load_json


def receiver(purpose, read, variant, request):
    if variant != "C":
        return judge(purpose, read, variant, request)
    if purpose == "locate":
        if read("spoken_target") != read("target_relation"):
            return "clarify_target"
        offset = read("relative_x")
        if not isinstance(offset, (int, float)):
            return HOLD
        return "within_tolerance" if abs(offset) <= 1 else "outside_tolerance"
    if purpose == "recover":
        if read("process_state") == "completed":
            return "verify"
        return "align" if read("operation") == "release" else "inspect"
    if purpose == "handoff":
        return read("assignee") if read("process_state") == "started" else "wait"
    return judge(purpose, read, "B", request)


def evaluate(suite, heldout):
    for case in suite["cases"]:
        request = {**suite["defaults"], **case["request"]}
        token = pack_frames([synthetic_observation(case["id"], case["facts"])], {})[0]
        for variant, expected in case["expected"].items():
            for mode in ("full", "trace_A", "contract") if heldout else ("full", "contract"):
                audit = {}
                value, fields, root, primary, extra, micros = pipeline(
                    token, request, variant, mode, case["fetch"],
                    receiver=receiver, audit=audit)
                assert primary + extra == sum(value for key, value in audit.items() if key.endswith("_bytes"))
                yield dict(case=case["id"], work=request["work"], receiver=variant,
                           mode=mode, expected=expected, actual=value,
                           correct=int(value == expected),
                           hold=int(value == HOLD), false_assertion=int(value != HOLD and value != expected),
                           resolved_root=int(root), fields=fields, total_bytes=primary + extra,
                           processing_us=round(micros, 3), **audit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fixtures", type=Path, default=Path("docs/fixtures"))
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    frozen = args.output / "baseline.json"
    frozen.write_bytes(encode({"table": TABLE, "sha256": hashlib.sha256(encode(TABLE)).hexdigest()}))
    for label, filename, heldout in (
        ("cost-breakdown", "composition-contract-cases.json", False),
        ("heldout", "composition-frozen-holdout.json", True),
    ):
        rows = list(evaluate(load_json((args.fixtures / filename).read_bytes()), heldout))
        with (args.output / (label + ".csv")).open("x", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        print(label)
        for mode in ("full", "trace_A", "contract"):
            group = [row for row in rows if row["mode"] == mode]
            if group:
                print(mode, len(group), {key: sum(row[key] for row in group) for key in
                      ("correct", "hold", "false_assertion", "resolved_root", "fields", "total_bytes",
                       "primary_envelope_bytes", "inline_bytes", "reference_bytes", "request_bytes", "response_bytes")})


if __name__ == "__main__":
    main()

