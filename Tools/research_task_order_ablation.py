"""Small, deterministic falsification pilot for omitted operation history."""
from __future__ import annotations

import json
import sys
from datetime import datetime
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Tools"))
import placement_study as study

DATA = ROOT / "docs/fixtures/order-ablation-development-v1"


def main() -> Path:
    case_path, answer_path = DATA / "cases.json", DATA / "answers.json"
    cases = json.loads(case_path.read_text(encoding="utf-8"))
    answers = json.loads(answer_path.read_text(encoding="utf-8"))
    if len(cases) != 8 or len(answers) != len(cases):
        raise ValueError("expected eight paired development cases and separate answer keys")

    # Confirm each pair collides under the tested summary while gold answers differ.
    collision_pairs = []
    for offset in range(0, len(cases), 2):
        left, right = cases[offset:offset + 2]
        left_projection = study.project(left, "summary")
        right_projection = study.project(right, "summary")
        left_projection.pop("id")
        right_projection.pop("id")
        if left_projection != right_projection:
            raise AssertionError(f"pair does not share summary: {left['id']}, {right['id']}")
        if answers[left["id"]]["second"] == answers[right["id"]]["second"]:
            raise AssertionError("paired answer key must differ for the omitted second operation")
        collision_pairs.append([left["id"], right["id"]])

    rows = study.deterministic(cases)
    result = study.evaluate(cases, rows, answers)
    result["protocol"] = {
        "purpose": "falsify whether first/last/max-gap summary preserves second-operation answers",
        "profiles": list(study.PROFILES),
        "cases": len(cases),
        "questions": len(cases) * len(study.FIELDS),
        "paired_summary_collisions": collision_pairs,
        "answer_key_separate_from_projection": True,
        "dataset_status": "new post-hoc development pilot; not blind or a real-work generalization test",
        "timing": "local Python projection/decode/serialization only; 30 measured repetitions per case/profile",
    }
    result["hashes"] = {
        path.name: sha256(path.read_bytes()).hexdigest()
        for path in (case_path, answer_path, Path(__file__), Path(study.__file__))
    }
    report_dir = ROOT / "SceneTokenLogs" / datetime.now().strftime("order-ablation-%Y%m%d-%H%M%S-%f")
    report_dir.mkdir(parents=True, exist_ok=False)
    output = report_dir / "report.json"
    output.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    compact = {
        "report": output.relative_to(ROOT).as_posix(),
        "cases": len(cases),
        "questions": len(cases) * len(study.FIELDS),
        "totals": {
            profile: {
                "correct": result["totals"][profile].get("correct", 0),
                "missing": result["totals"][profile].get("missing", 0),
                "wrong": result["totals"][profile].get("wrong", 0),
                "bytes": result["totals"][profile]["bytes"],
                "median_us": result["totals"][profile]["us"]["median"],
                "p95_us": result["totals"][profile]["us"]["p95"],
            }
            for profile in study.PROFILES
        },
        "classification": result["protocol"]["dataset_status"],
    }
    (report_dir / "summary.json").write_text(json.dumps(compact, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(compact, ensure_ascii=False))
    return output


if __name__ == "__main__":
    main()
