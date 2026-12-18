"""Run and summarize the Quest-free composition comparisons with fixed inputs."""

import argparse
from collections import Counter
from hashlib import file_digest
from pathlib import Path
from statistics import median
import subprocess
import sys

from unity_observation_pipeline import encode, load_json


TOOLS = Path(__file__).resolve().parent
FIXTURES = TOOLS.parent / "docs" / "fixtures"


def command(script, *arguments):
    subprocess.run([sys.executable, "-B", str(TOOLS / script), *(str(arg) for arg in arguments)], check=True)


def measure(output, name, inputs, repeats):
    summary = {}
    for compression in ("none", "gzip"):
        samples = []
        for number in range(1, repeats + 1):
            path = output / f"{name}-{compression}-{number}.json"
            command("compare_remote_scene_queries.py", *inputs, path, *(["--gzip"] if compression == "gzip" else []))
            samples.append(load_json(path.read_bytes()))
        if any(row["inputs"] != samples[0]["inputs"] for row in samples):
            raise ValueError("Input changed during the comparison")
        summary[compression] = {}
        for method, first in samples[0]["results"].items():
            rows = [row["results"][method] for row in samples]
            if any(row["answers"] != first["answers"] for row in rows):
                raise ValueError(f"The same workload produced different answers for {method}")
            summary[compression][method] = {
                "correct": sum(answer["correct"] for answer in first["answers"]), "questions": len(first["answers"]),
                "request_bytes": [row["request_bytes"] for row in rows],
                "response_bytes": [row["response_bytes"] for row in rows],
                "elapsed_ms_median": median(row["elapsed_ns"] for row in rows) / 1_000_000,
            }
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--drone-observations", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("repeats must be positive")
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    root = FIXTURES / "unity-observation-v1"
    panel = root / "panel-holdout"
    cases = {
        "authored_panel": (panel / "observations.jsonl", panel / "config.json", panel / "workload.json"),
        "archived_drone_unity": (args.drone_observations, root / "automation-config.json", root / "dynamic-purpose-requests.json"),
    }
    summary = {"repeats": args.repeats, "transport_cases": {name: measure(output, name, inputs, args.repeats)
                                                           for name, inputs in cases.items()}}
    rules = output / "pump-rules.jsonl"
    command("evaluate_scene_token_retrieval.py", FIXTURES / "semantic-retrieval-holdout-v2", rules, "--rules-only")
    rule_rows = [load_json(line) for line in rules.read_bytes().splitlines()[1:]]
    summary["pump_rules"] = {"conditions": len(rule_rows),
                             "outcomes": dict(Counter(row["scores"][0]["target_outcome"] for row in rule_rows))}
    command("run_local_cooperation_probe.py", output / "cooperation-http")
    command("evaluate_workbench_questions.py", output / "workbench-knowledge.json", "--seeds", 20)
    command("run_support_context_probes.py", FIXTURES / "support-context-probes-v1.json", output / "support-probes.csv")
    command("run_information_ablation.py", FIXTURES / "information-ablation-v1" / "suite.json", output / "ablation",
            "--repeats", 5, "--combine", "no_relations+no_time", "--combine", "no_relations+no_evidence",
            "--combine", "no_time+no_evidence")
    summary["artifact_sha256"] = {}
    for path in sorted(output.rglob("*")):
        if path.is_file():
            with path.open("rb") as stream:
                summary["artifact_sha256"][path.relative_to(output).as_posix()] = file_digest(stream, "sha256").hexdigest()
    (output / "summary.json").write_bytes(encode(summary))


if __name__ == "__main__":
    main()
