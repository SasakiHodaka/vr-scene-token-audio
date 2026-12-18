"""One-time holdout evaluation of the frozen item-level F revision."""
from __future__ import annotations

import json
from datetime import datetime
from hashlib import sha256
from pathlib import Path

import research_task_situation_adaptation as experiment
import situation_token_policy as policy

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs/fixtures/situation-adaptation-holdout-v2"


def main() -> Path:
    cases_path = DATA / "cases.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    # Freeze the situation-derived layout and field subset before opening the key.
    selected = {c["id"]: policy.inspect_observations(c["events"]) for c in cases}
    records = {c["id"]: policy.select_detail_records(c["events"]) for c in cases}
    answers_path = DATA / "answers.json"
    answers = json.loads(answers_path.read_text(encoding="utf-8"))
    if set(answers) != {c["id"] for c in cases}:
        raise ValueError("unpaired holdout answer key")
    available = experiment.evaluate(cases, answers, "available")
    unavailable = experiment.evaluate(cases, answers, "unavailable")
    late = experiment.evaluate(cases, answers, "late")
    result = {
        "protocol": {
            "status": "reclassified as F2 development data after results informed the compact operation-order spine; not blind evaluation",
            "cases": len(cases), "queries_per_case": ["last", "second"],
            "question_and_gold_not_given_to_situation_selector": True,
            "primary_comparison": "F_situation_fetch before vs F2_item_fetch selected fields plus fallback",
            "rule_hash": sha256(Path(policy.__file__).read_bytes()).hexdigest(),
        },
        "selected_layouts": selected, "selected_records": records,
        "available_retrieval": available, "unavailable_retrieval": unavailable,
        "late_retrieval": late,
        "hashes": {p.name: sha256(p.read_bytes()).hexdigest()
                   for p in (cases_path, answers_path, Path(__file__), Path(experiment.__file__), Path(policy.__file__))},
    }
    output_dir = ROOT / "SceneTokenLogs" / datetime.now().strftime("f2-item-holdout-%Y%m%d-%H%M%S-%f")
    output_dir.mkdir(parents=True, exist_ok=False)
    report = output_dir / "report.json"
    report.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    summary = {"report": report.relative_to(ROOT).as_posix(), "protocol": result["protocol"],
               "available": {m: {k: v for k, v in values.items()
                                 if k in ("accuracy", "correct", "bytes", "retrieval_requests", "total_round_trips", "latency_us")}
                             for m, values in available["totals"].items()},
               "unavailable": {m: {k: v for k, v in values.items()
                                   if k in ("accuracy", "correct", "bytes", "retrieval_requests", "successful_retrievals")}
                               for m, values in unavailable["totals"].items()},
               "late": {m: {k: v for k, v in values.items()
                            if k in ("accuracy", "correct", "bytes", "retrieval_requests", "total_round_trips")}
                        for m, values in late["totals"].items()}}
    (output_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return report


if __name__ == "__main__":
    main()
