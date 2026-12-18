"""Save a reproducible PC example of task/stage-aware Scene Token selection."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import platform
from time import perf_counter

from scene_token_contract_composition import compose
from unity_observation_pipeline import Receiver, deliver, encode, present, produce, read_observations


CASES = (
    ("assembly_during", {"task": "assembly", "stage": "during"}),
    ("repair_during", {"task": "repair", "stage": "during"}),
    ("assembly_before", {"task": "assembly", "stage": "before"}),
    ("assembly_after", {"task": "assembly", "stage": "after"}),
)


def work_definition_reference(observations):
    """Retain only definition references explicitly present in source rows."""
    references = Counter()
    for row in observations:
        reference = next((row[key] for key in (
            "work_definition_reference", "work_definition_ref", "assembly_definition_ref"
        ) if isinstance(row.get(key), dict)), None)
        if reference is None:
            reference = {"definition_id": row.get("work_definition_id"),
                         "version": row.get("work_definition_version")}
            if not present(reference["definition_id"]) and not present(reference["version"]):
                continue
        has_reference = True
        if reference.get("status") in {"not_acquired", "not_present_in_source"}:
            continue
        if isinstance(reference.get("value"), dict):
            reference = reference["value"]
        definition_id = reference.get("definition_id", reference.get("id"))
        version = reference.get("version")
        definition_id = str(definition_id).strip() if present(definition_id) else None
        version = str(version).strip() if present(version) else None
        if has_reference:
            references[(definition_id, version)] += 1
    ordered = sorted(references, key=lambda item: (item[0] or "", item[1] or ""))
    rows_with_reference = sum(references.values())
    if not ordered:
        return {"status": "not_present_in_source", "id": None, "version": None,
                "source_rows_with_reference": 0}
    if len(ordered) > 1:
        return {"status": "mixed_in_source",
                "source_rows_with_reference": rows_with_reference,
                "references": [{"id": item[0], "version": item[1],
                                "source_rows": references[item]} for item in ordered]}
    definition_id, version = ordered[0]
    return {"status": "present_in_source" if definition_id and version else "incomplete_in_source",
            "id": definition_id, "version": version,
            "source_rows_with_reference": rows_with_reference}


def run(source: Path, output: Path, subject: str, contract: str):
    raw = source.read_bytes()
    observations = read_observations(source)
    packet = produce(observations, {})
    frame = packet["tokens"][-1]
    token = deliver(packet, contract, frame["index"])
    if token is None:
        raise ValueError("Latest observation frame cannot satisfy requested contract")
    receiver = Receiver(encode(token))
    rows = []
    for name, context in CASES:
        started = perf_counter()
        result = compose(receiver, [{"purpose": "operations", "subject": subject,
                                    "role": "learner", "skill": "novice", **context}])
        composition_ms = (perf_counter() - started) * 1000
        decision = result["decisions"][0]
        fragment_id = result["judgments"][0]
        rows.append({"case": name, "decision": decision,
                     "fragment": result["fragments"].get(fragment_id),
                     "selected_fragment_bytes": (len(encode(result["fragments"][fragment_id]))
                                                 if fragment_id else 0),
                     "composition_elapsed_ms": round(composition_ms, 3)})
    operations = [row for row in observations if row.get("kind") == "operation"]
    identified_targets = sum(bool(present(row.get("target_id"))) for row in operations)
    artifact = {"schema": "scene-token-purpose-context-smoke/2",
                "provenance": "synthetic/replayed PC observation; implementation smoke, not research evaluation",
                "dataset": {
                    "scenario_id": source.parent.name,
                    "acquisition_method": "replay_saved_observation_jsonl",
                    "artifact_generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                    "source_acquisition_time_utc": None,
                    "source_acquisition_time_status": "not_recorded_in_source",
                    "record_count": len(observations),
                    "record_kind_counts": dict(sorted(Counter(row.get("kind", "unknown")
                                                               for row in observations).items())),
                    "execution_mode_counts": dict(sorted(Counter(row.get("execution_mode", "unknown")
                                                                   for row in observations).items())),
                    "operation_target_ids": {"operations": len(operations),
                                             "observed": identified_targets,
                                             "unavailable": len(operations) - identified_targets},
                    "work_definition_reference": work_definition_reference(observations),
                    "runtime": {"python": platform.python_version(),
                                "os": platform.system(), "os_release": platform.release()},
                    "ai_model": "not_invoked",
                    "asr_model": "not_invoked",
                    "research_evaluation": False},
                "source_sha256": sha256(raw).hexdigest(), "source": str(source),
                "source_contract": contract, "subject": subject,
                "shared_token_version": rows[0]["fragment"]["version"] if rows[0]["fragment"] else None,
                "cases": rows}
    with output.open("xb") as stream:
        stream.write(encode(artifact) + b"\n")
    return artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--subject", default="motor")
    parser.add_argument("--contract", default="F")
    args = parser.parse_args()
    artifact = run(args.source, args.output, args.subject, args.contract)
    print(f"saved {args.output} ({len(artifact['cases'])} task/stage contexts)")


if __name__ == "__main__":
    main()
