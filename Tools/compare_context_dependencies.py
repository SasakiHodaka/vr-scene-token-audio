"""Evaluate field requirements under task, person, and work-stage contrasts."""

import argparse
import csv
from pathlib import Path

from scene_token_collaboration import export_frame, validate
from unity_observation_pipeline import SCHEMA, encode, key, load_json, produce


IN_PROGRESS = {"assembly": "fit_verified", "inspection": "reading_in_range",
               "repair": "fault_resolved", "training": "attempt_valid"}
PHASE_FIELDS = {"start": "entry_verified", "end": "completion_verified"}
FIXED_FIELDS = {"task", "phase", "role", "skill", "entry_verified",
                "fit_verified", "practice_stage", "support_style"}


def decide(purpose, get):
    if purpose == "handoff":
        return [decide("readiness", get), decide("guidance", get)]
    if purpose == "overview":
        return get("phase")
    if purpose == "risk_review":
        return "clear" if get("review_condition") else "review"
    if purpose == "readiness":
        stage = get("phase")
        evidence = IN_PROGRESS[get("task")] if stage == "during" else PHASE_FIELDS[stage]
        return "ready" if get(evidence) else "review"
    if purpose == "guidance":
        if get("role") == "verifier":
            return "request_evidence"
        skill = get("skill")
        if skill == "expert":
            return "watch"
        if skill == "intermediate":
            return "ask_cause" if get("repeated_failure") else "watch"
        stage = get("practice_stage")
        if stage == "first":
            return "demonstrate"
        if stage == "independent":
            return "watch" if get("unassisted_success") else "prompt"
        return "question" if get("support_style") == "inquiry" else "hint"
    raise ValueError(purpose)


def run_case(case, facts):
    """Carry synthetic facts as individually rooted cells in the existing v1 schema."""
    session = case["id"]
    observed = [
        {"schema": SCHEMA, "session_id": session, "clock_id": "synthetic-clock",
         "coordinate_frame": "unity_world", "execution_mode": "unity_runtime_unverified",
         "sequence": index, "event_id": f"{session}/{field}", "observed_at_s": 0,
         "kind": "native", "source": "authored_counterfactual", "field": field, "value": value}
        for index, (field, value) in enumerate(facts.items(), 1)
    ]
    packet = produce(observed, {})
    frame = packet["tokens"][0]
    for item in observed:
        frame["snapshot"]["state_end"][key("synthetic", "context", item["field"])] = {
            "value": item["value"], "observed_at_s": 0, "evidence_id": item["event_id"],
        }
    token = load_json(encode(export_frame(packet, frame)))
    validate(token)
    used, evidence = [], []

    def read(field):
        used.append(field)
        cell = token["state"]["entities"][key("synthetic", "context", field)]
        evidence.append(cell["evidence_id"])
        return cell["value"]

    try:
        actual = decide(case["purpose"], read)
    except KeyError:
        actual = "hold"
    return actual, used, evidence, len(encode(token))


def compare(cases, bases):
    for case in cases:
        facts = {**bases[case["base"]], **case.get("change", {})}
        full, used, roots, _ = run_case(case, facts)
        if full != case["expected"] or len(roots) != len(used):
            raise ValueError(f"Baseline did not match authored expectation: {case['id']}")
        variants = [("full", None, facts)]
        variants += [("omit", field, {k: v for k, v in facts.items() if k != field}) for field in facts]
        variants += [(label, None, {k: v for k, v in facts.items() if k in permitted})
                     for label, permitted in (("fixed", FIXED_FIELDS), ("conditional", set(used)))]
        for variant, omitted, selected in variants:
            actual, _, root_ids, token_bytes = run_case(case, selected)
            yield dict(case=case["id"], axis=case["axis"], purpose=case["purpose"], task=facts["task"],
                       phase=facts["phase"], skill=facts["skill"], variant=variant, omitted=omitted or "",
                       expected=case["expected"], actual=actual, correct=int(actual == case["expected"]),
                       false_assertion=int(actual != "hold" and actual != case["expected"]),
                       roots="|".join(root_ids), fields=len(selected), token_bytes=token_bytes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    fixture = load_json(args.cases.read_bytes())
    rows = list(compare(fixture["cases"], fixture["bases"]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(fixture['cases'])} synthetic cases, {len(rows)} comparisons")


if __name__ == "__main__":
    main()
