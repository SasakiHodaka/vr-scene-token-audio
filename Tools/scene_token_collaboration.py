"""Export and validate the v1 collaboration envelope from Unity capture Tokens."""

import argparse
import re
from pathlib import Path

from unity_observation_pipeline import TOKEN, encode, load_json, number

SCHEMA = "scene-token-collaboration/1"
REFERENCE_KINDS = {"support_history", "prior_observations", "work_catalog"}


def validate(token):
    """Check invariants that cannot be represented by JSON Schema alone."""
    if token["schema"] != SCHEMA:
        raise ValueError("Unsupported collaboration schema")
    meta = token["metadata"]
    end = meta["at_s"]
    if not number(end) or end < 0:
        raise ValueError("Invalid token boundary")
    index = {}
    sequences = {}
    for row in [*token["events"], *meta["evidence"].values()]:
        identifier = row["event_id"]
        sequence = row["sequence"]
        if (row["session_id"], row["clock_id"]) != (meta["session_id"], meta["clock_id"]):
            raise ValueError("Mixed observation identity")
        if not number(row["observed_at_s"]) or not 0 <= row["observed_at_s"] <= end:
            raise ValueError("Observation outside token boundary")
        if type(sequence) is not int or not 1 <= sequence <= meta["last_sequence"]:
            raise ValueError("Observation sequence outside token boundary")
        if index.setdefault(identifier, row) != row or sequences.setdefault(sequence, identifier) != identifier:
            raise ValueError("Conflicting observation identity")
    if any(key != row["event_id"] for key, row in meta["evidence"].items()):
        raise ValueError("Evidence key differs from observation identity")
    event_sequences = [row["sequence"] for row in token["events"]]
    if event_sequences != sorted(set(event_sequences)):
        raise ValueError("Events must be ordered and unique")
    for group in (*token["state"].values(), token["relations"]):
        for cell in group.values():
            at = cell["observed_at_s"]
            root = index.get(cell["evidence_id"])
            expiry = cell.get("valid_until_s")
            if not number(at) or not 0 <= at <= end or root is None or root["observed_at_s"] != at:
                raise ValueError("State or relation has inconsistent evidence")
            if expiry is not None and (not number(expiry) or expiry < at):
                raise ValueError("Freshness expires before observation")
            if "conflicting_evidence_id" in cell or cell.get("observation_status") == "conflict":
                other = index.get(cell.get("conflicting_evidence_id"))
                if (cell.get("observation_status") != "conflict" or cell["value"] is not None
                        or other is None or other["sequence"] >= root["sequence"]):
                    raise ValueError("Invalid conflict evidence")
    references = set()
    for reference in token["references"]:
        kind, identifier, version = (reference[k] for k in ("kind", "id", "version"))
        key = (kind, identifier, version)
        at = reference["observed_at_s"]
        if (kind not in REFERENCE_KINDS or not identifier or not version or key in references
                or not re.fullmatch(r"[a-f0-9]{64}", reference["sha256"])
                or not number(at) or not 0 <= at <= end):
            raise ValueError("Invalid external reference")
        references.add(key)


def export_frame(packet, frame, references=()):
    if packet["schema"] != TOKEN:
        raise ValueError("Expected a Unity observation Token")
    snapshot = frame["snapshot"]
    if snapshot["catalog_evidence_id"] != "catalog-declaration":
        raise ValueError("Unsupported catalog evidence identity")
    token = {
        "schema": SCHEMA,
        "metadata": dict(packet["metadata"], index=frame["index"], at_s=frame["at_s"],
                         last_sequence=snapshot["last_sequence"], observation_gap=snapshot["observation_gap"],
                         effective_catalog_version=snapshot["catalog_version"],
                         effective_catalog_complete=snapshot["catalog_complete"], evidence=snapshot["evidence"]),
        "state": {"entities": snapshot["state_end"], "processes": snapshot["process_states"]},
        "events": frame["events"],
        "relations": snapshot["relations"],
        "references": list(references),
    }
    validate(token)
    return token


def unity_frame(token):
    validate(token)
    meta = token["metadata"]
    return {
        "index": meta["index"], "at_s": meta["at_s"], "events": token["events"],
        "snapshot": {
            "state_end": token["state"]["entities"], "process_states": token["state"]["processes"],
            "relations": token["relations"], "evidence": meta["evidence"],
            "last_sequence": meta["last_sequence"], "observation_gap": meta["observation_gap"],
            "catalog_complete": meta["effective_catalog_complete"],
            "catalog_version": meta["effective_catalog_version"],
            "catalog_evidence_id": "catalog-declaration",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    packet = load_json(args.input.read_bytes())
    exported = []
    for frame in packet["tokens"]:
        wire = encode(export_frame(packet, frame))
        if unity_frame(load_json(wire)) != frame:
            raise ValueError("Unity frame changed on round trip")
        exported.append((frame["index"], wire))
    if not exported:
        raise ValueError("No Unity frames to export")
    args.output.mkdir(parents=True, exist_ok=True)
    for index, wire in exported:
        (args.output / f"{index}.json").write_bytes(wire)
    print(f"{len(exported)} collaboration tokens, exact Unity frame round trip")


if __name__ == "__main__":
    main()
