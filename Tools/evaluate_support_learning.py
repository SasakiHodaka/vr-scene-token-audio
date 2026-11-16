"""Describe fixed/history-adaptive outcomes; never infer counterfactual benefit.

Input: SupportAttemptJournal JSONL. Training records never enter evaluation.
CLI output deliberately cannot authorize policy adoption.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
from statistics import mean


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def reject_constant(value):
    raise ValueError(f"Non-finite JSON constant: {value}")


def load_records(path: Path) -> list[dict]:
    records = []
    ids = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line, object_pairs_hook=unique_keys, parse_constant=reject_constant)
        if row.get("schemaVersion") != 1 or not row.get("attemptId"):
            raise ValueError(f"Invalid schema/ID at line {line_number}")
        if row["attemptId"] in ids:
            raise ValueError("Duplicate attempt ID")
        ids.add(row["attemptId"])
        records.append(row)
    return records


def independent(row: dict) -> bool:
    return (row["outcome"] == 1 and row["retries"] == 0 and row["expertQuestions"] == 0
            and not row.get("expertIntervened", False)
            and all(not item.get("subtitlePresented") and not item.get("audioQueued")
                    and item["action"] != 3 for item in row["support"]))


def summarize(rows: list[dict]) -> dict:
    determined = [row for row in rows if row["outcome"] in (1, 2)]
    return {
        "attempts": len(rows), "determined": len(determined),
        "undetermined": sum(row["outcome"] == 0 for row in rows),
        "success_rate": mean(row["outcome"] == 1 for row in determined) if determined else None,
        "independent_success_rate": mean(independent(row) for row in determined) if determined else None,
        "mean_presented_support": mean(sum(bool(x.get("subtitlePresented") or x.get("audioQueued"))
                                            for x in row["support"]) for row in rows) if rows else None,
        "mean_retries": mean(row["retries"] for row in determined) if determined else None,
        "mean_duration_seconds": mean(row["durationSeconds"] for row in determined) if determined else None,
    }


def compare(records: list[dict], split: int, synthetic: bool, candidate_version: str) -> dict:
    if split not in (1, 2):
        raise ValueError("Evaluation must use validation or test split")
    by_id = {}
    sessions = {}
    final_trials = set()
    groups = defaultdict(lambda: {"fixed": [], "adaptive": []})
    checkpoints = 0
    completed_trials = {row.get("trialId") or row["attemptId"] for row in records if row.get("endedUtc")}
    for row in records:
        if row["attemptId"] in by_id:
            raise ValueError("Duplicate attempt ID")
        if row.get("schemaVersion") != 1:
            raise ValueError("Unknown schema")
        for key in ("learnerId", "sessionId", "processId", "taskVersion", "tokenSchemaVersion", "policyVersion",
                    "beforeTokenId", "afterTokenId", "outcomeSource"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"Missing {key}")
        if (any(type(row.get(k)) is not int for k in ("split", "outcome", "mode", "level"))
                or row.get("split") not in (0, 1, 2) or row.get("outcome") not in (0, 1, 2) or row.get("mode") not in (0, 1)):
            raise ValueError("Unknown enum")
        if row.get("level") not in (1, 2, 3) or type(row.get("synthetic")) is not bool:
            raise ValueError("Invalid level or data origin")
        for key in ("durationSeconds", "retries", "expertQuestions"):
            value = row.get(key)
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise ValueError(f"Invalid {key}")
        if any(type(row[k]) is not int for k in ("retries", "expertQuestions")):
            raise ValueError("Retry/question counts must be integers")
        if not isinstance(row.get("support"), list):
            raise ValueError("Missing support exposures")
        for exposure in row["support"]:
            if exposure.get("action") not in (0, 1, 2, 3):
                raise ValueError("Invalid exposure action")
        session = row["sessionId"]
        if session in sessions and sessions[session] != row["split"]:
            raise ValueError("A session spans training/evaluation splits")
        sessions[session] = row["split"]
        for evidence_id in row.get("historyEvidenceIds", []):
            evidence = by_id.get(evidence_id)
            if evidence is None or evidence["split"] != 0 or evidence["outcome"] == 0:
                raise ValueError("History leakage or future/missing evidence")
            for key in ("learnerId", "processId", "taskVersion", "level", "synthetic", "tokenSchemaVersion"):
                if evidence[key] != row[key]:
                    raise ValueError("History context mismatch")
        by_id[row["attemptId"]] = row
        if not row.get("endedUtc"):
            checkpoints += 1
            if (row.get("trialId") or row["attemptId"]) in completed_trials:
                continue
            if row["outcome"] != 0:
                raise ValueError("Unfinished trial cannot have a determined outcome")
        trial_key = row.get("trialId") or row["attemptId"]
        if row.get("endedUtc"):
            if trial_key in final_trials:
                raise ValueError("Multiple final outcomes for one trial")
            final_trials.add(trial_key)
        if row["split"] != split or row["synthetic"] != synthetic:
            continue
        if row["mode"] == 0 and row["policyVersion"] == "fixed-v1":
            arm = "fixed"
        elif row["mode"] == 1 and row["policyVersion"] == candidate_version:
            arm = "adaptive"
        else:
            continue
        # Do not pool different learners, levels, task versions or token schemas.
        key = tuple(row[k] for k in ("learnerId", "processId", "taskVersion", "level", "tokenSchemaVersion"))
        groups[key][arm].append(row)
    strata = []
    for key, arms in sorted(groups.items()):
        fixed, adaptive = summarize(arms["fixed"]), summarize(arms["adaptive"])
        comparable = fixed["determined"] > 0 and adaptive["determined"] > 0
        strata.append({"context": list(key), "fixed": fixed, "adaptive": adaptive,
                       "both_arms_present": comparable,
                       "independent_success_rate_difference":
                           adaptive["independent_success_rate"] - fixed["independent_success_rate"] if comparable else None})
    return {
        "schemaVersion": 1, "split": split, "synthetic": synthetic,
        "candidateVersion": candidate_version, "checkpoint_records": checkpoints,
        "strata": strata, "adoptionEligible": False,
        "interpretation": "Descriptive outcomes only. No randomized assignment or causal benefit verified. "
                          "Missing arms and undetermined outcomes are not successes. "
                          "Independent reviewed evaluation is required before policy adoption.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    parser.add_argument("--split", choices=("validation", "test"), default="test")
    parser.add_argument("--synthetic", action="store_true")
    parser.add_argument("--candidate-version", default="history-rule-v1")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (args.output.resolve() == args.journal.resolve()
            or (args.output.exists() and args.journal.exists() and args.output.samefile(args.journal))):
        parser.error("Output must not overwrite the source journal")
    report = compare(load_records(args.journal), 1 if args.split == "validation" else 2,
                     args.synthetic, args.candidate_version)
    report["journalSha256"] = hashlib.sha256(args.journal.read_bytes()).hexdigest()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{len(report['strata'])} strata; adoptionEligible=false; {args.output}")


if __name__ == "__main__":
    main()
