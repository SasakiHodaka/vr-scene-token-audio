"""Evaluate frozen item-level F plus compact operation-order spine on a new fixture."""
from __future__ import annotations

import json
from datetime import datetime
from hashlib import sha256
from pathlib import Path

import research_task_situation_adaptation as experiment
import situation_token_policy as policy

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs/fixtures/situation-adaptation-holdout-v4"


def main() -> Path:
    cases_path, answers_path = DATA / "cases.json", DATA / "answers.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    selected = {c["id"]: policy.inspect_observations(c["events"]) for c in cases}
    selected_records = {c["id"]: policy.select_detail_records(c["events"]) for c in cases}
    answers = json.loads(answers_path.read_text(encoding="utf-8"))
    if set(answers) != {c["id"] for c in cases}:
        raise ValueError("unpaired answer key")
    available = experiment.evaluate(cases, answers, "available")
    unavailable = experiment.evaluate(cases, answers, "unavailable")
    late = experiment.evaluate(cases, answers, "late")
    result = {
        "protocol": {
            "status": "separate synthetic holdout authored after F2 rule and field layout were frozen; not blind, third-party, or real-world validation",
            "cases": len(cases), "queries_per_case": ["last", "second"],
            "query_and_gold_not_given_to_selector": True,
            "operation_target_order_spine": "retains ordered target IDs; actions, timestamps, rejection/phase/speech details remain item-selected",
            "rule_sha256": sha256(Path(policy.__file__).read_bytes()).hexdigest(),
            "field_layout_sha256": sha256(Path(experiment.__file__).read_bytes()).hexdigest(),
        },
        "selected_layouts": selected, "selected_detail_records": selected_records,
        "available": available, "unavailable": unavailable, "late": late,
        "hashes": {p.name: sha256(p.read_bytes()).hexdigest()
                   for p in (cases_path, answers_path, Path(__file__),
                             Path(policy.__file__), Path(experiment.__file__))},
    }
    folder = ROOT / "SceneTokenLogs" / datetime.now().strftime("f2-final-holdout-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True, exist_ok=False)
    report = folder / "report.json"
    report.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    modes = ("F_situation_fetch", "F2_item_fetch")
    compact = {"report": report.relative_to(ROOT).as_posix(), "protocol": result["protocol"],
               "available": {mode: available["totals"][mode] for mode in modes},
               "unavailable": {mode: unavailable["totals"][mode] for mode in modes},
               "late": {mode: late["totals"][mode] for mode in modes}}
    (folder / "summary.json").write_text(json.dumps(compact, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(compact, ensure_ascii=False))
    return report


if __name__ == "__main__":
    main()
