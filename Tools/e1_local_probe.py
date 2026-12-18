"""Local-only exploratory rejection question on a balanced subset of E1."""
import json
import sys
from datetime import datetime
from pathlib import Path

import local_agent_team as team
import study_task_information as study


def run(folder):
    records = json.loads((folder / "results.json").read_text(encoding="utf8"))["trials"]
    selected = [r for flag in (True, False) for r in
                [t for t in records if t["truth"]["events"]["rejected"] == flag][:4]]
    if len(selected) != 8:
        raise ValueError("Need four trials per class")
    models = team.doctor()
    dest = folder / datetime.now().strftime("local-%Y%m%d-%H%M%S-%f.jsonl")
    print(dest, flush=True)
    with dest.open("x", encoding="utf8") as out:
        for i, trial in enumerate(selected):
            rows = study.read_observations(folder / (trial["name"] + ".jsonl"))
            packet = study.produce(rows, {})
            summary = study.project(rows, packet, "summary")
            inputs = [("summary", summary), ("focused", {"history": {"rejected": summary["history"]["rejected"]}}),
                      ("state", study.project(rows, packet, "state"))]
            for mode, data in inputs[i % 3:] + inputs[:i % 3]:
                response = team.ask(team.REVIEWER,
                    "Was any attachment attempt rejected? Only use history.rejected. "
                    "If absent return unknown. Empty list means no. Nonempty means yes.",
                    data, {"answer": {"type":"string", "enum":["yes","no","unknown"]}}, models, fresh=True)
                expected = "unknown" if mode == "state" else (
                    "yes" if trial["truth"]["events"]["rejected"] else "no")
                print(json.dumps(dict(trial=trial["name"], mode=mode, expected=expected,
                                      digest=models[team.REVIEWER], response=response)), file=out, flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
