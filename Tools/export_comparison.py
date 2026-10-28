"""Bridge P0 design scenarios to C# comparison inputs; never infer ground truth."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
from validate_scenarios import validate, unique_object, reject_constant

STATES = {name: i for i, name in enumerate(("Pending", "InProgress", "Completed", "Blocked"))}


def convert(data, source_hash):
    report = validate(data)
    if report["status"] == "ERROR":
        raise ValueError("Scenario validation failed; inspect the P0 report before exporting.")
    approved = {s["id"] for s in report["evaluation_data"]["scenarios"]}
    development, research, skipped = [], [], []
    for scenario in data["scenarios"]:
        if scenario["category"] == "emergency":
            skipped.append(dict(scenario_id=scenario["id"], reason="Emergency control is P5; no speech metrics fabricated."))
            continue
        source_id = scenario["label"]["source_event"]
        source_index = next(i for i, e in enumerate(scenario["events"]) if e["id"] == source_id)
        source = scenario["events"][source_index]
        if source["kind"] != "speech":
            raise ValueError("Normal comparison requires a speech source event.")
        snapshot = copy.deepcopy(scenario["snapshot"])
        # Assignment precedes speech; corresponding state changes immediately following
        # the source are committed once, but future scripted actions are never observed.
        relevant = []
        for index, event in enumerate(scenario["events"]):
            if index > source_index:
                if (event["kind"] != "state_change" or source["at_s"] is None
                        or event["at_s"] != source["at_s"]):
                    break
            relevant.append(event)
        changes = []
        for event in relevant:
            if event["kind"] == "assignment":
                snapshot[event["process_id"]]["assignee"] = event["assignee"]
            elif event["kind"] == "state_change":
                snapshot[event["process_id"]]["state"] = event["after"]
                for pid in event.get("invalidate", []):
                    snapshot[pid]["state"] = "Pending"
                changes.append(dict(utteranceId=source_id, speakerId=source["actor"], targetProcessId=event["process_id"],
                                    hasStateChange=True, before=STATES[event["before"]], after=STATES[event["after"]],
                                    intent=0, priority=0))
        history = [dict(id=e["id"], kind=e["kind"], actor=e["actor"], processId=e.get("process_id"),
                        text=e.get("text", ""), description=e["description"],
                        hasTime=e["at_s"] is not None, atSeconds=e["at_s"] or 0)
                   for e in scenario["events"][:source_index]]
        label = scenario["label"]
        known = label["recipients"] is not None and label["basis"] == "task_use"
        case = dict(scenarioId=scenario["id"], reviewStatus=scenario["review"]["status"],
                    reviewer=scenario["review"].get("reviewer"), reviewDate=scenario["review"].get("date"),
                    reviewRationale=scenario["review"].get("rationale"), evaluationApproved=scenario["id"] in approved,
                    hasRequiredRecipients=known, requiredRecipients=copy.deepcopy(label["recipients"]) if known else [],
                    input=dict(utteranceId=scenario["id"]+"/"+source_id, speakerId=source["actor"], text=source["text"],
                               participants=copy.deepcopy(data["participants"]),
                               processes=[dict(id=p["id"], assignee=snapshot[p["id"]]["assignee"],
                                               state=STATES[snapshot[p["id"]]["state"]], prerequisites=copy.deepcopy(p["prerequisites"]))
                                          for p in data["processes"]],
                               history=history, spatialState=[], observedChanges=changes))
        development.append(case)
        if case["evaluationApproved"]:
            research.append(copy.deepcopy(case))
    def dataset(scope, cases):
        return dict(format="communication-comparison-v1", scope=scope, sourceSha256=source_hash, cases=cases)
    return dataset("development", development), dataset("research", research), skipped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    outputs = [args.output_dir / name for name in ("development-input.json", "research-input.json", "export-info.json")]
    if args.input.resolve() in [p.resolve() for p in outputs]:
        parser.error("Output must not overwrite input.")
    raw = args.input.read_bytes()
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_object, parse_constant=reject_constant)
    dev, research, skipped = convert(data, hashlib.sha256(raw).hexdigest())
    info = dict(development_cases=len(dev["cases"]), research_cases=len(research["cases"]), skipped=skipped,
                warnings=repeated_speech_warnings(dev),
                note="Candidate-label development smoke test only. No approvals or AI inference generated.")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for path, content in zip(outputs, (dev, research, info)):
        path.write_text(json.dumps(content, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(info, ensure_ascii=True))


def repeated_speech_warnings(dataset):
    warnings = []
    for case in dataset["cases"]:
        observation = case["input"]
        history = [e for e in observation["history"] if e["kind"] == "speech"]
        if (history and history[-1]["text"] == observation["text"]
                and history[-1]["actor"] != observation["speakerId"]):
            warnings.append(dict(scenario_id=case["scenarioId"], code="REPEATED_SOURCE_TEXT",
                                 reason="Different speakers repeat identical text. Verify source wording; input is preserved."))
    return warnings


if __name__ == "__main__":
    main()
