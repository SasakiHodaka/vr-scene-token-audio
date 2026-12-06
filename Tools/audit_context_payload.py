"""Read-only accounting/derivability audit of existing context/1 wire files.

This does not implement an alternative Token format or an omission decoder.
"""
import argparse
from collections import Counter
import hashlib
from pathlib import Path

from context_scene_token import Receiver, checkpoints, key, materialize
from offline_scene_token import encode, entity, load_json


def partition(packet):
    """Partition canonical UTF-8 bytes exactly; syntax/key labels are metadata.

Whole state/record/relation subtrees include their internal keys and punctuation.
Only their outer property labels and surrounding framing stay in metadata.
"""
    totals = Counter()
    def category(path):
        if len(path) == 3 and path[0] == "tokens":
            return {"state_end": "state", "relations": "relations_cache"}.get(path[2])
        if len(path) == 5 and path[0] == "tokens" and path[2] == "events":
            return {"event": "events_source", "before_known": "events_undo", "relations": "relations_history"}.get(path[4])
        return None
    def emit(value, path=()):
        group = category(path)
        if group:
            wire = encode(value)
            totals[group] += len(wire)
            return wire
        if isinstance(value, dict):
            fragments = []
            totals["metadata_and_framing"] += 2 + max(0, len(value)-1)
            for name in sorted(value):
                label = encode(name)+b":"
                totals["metadata_and_framing"] += len(label)
                fragments.append(label+emit(value[name], path+(name,)))
            return b"{"+b",".join(fragments)+b"}"
        if isinstance(value, list):
            totals["metadata_and_framing"] += 2 + max(0, len(value)-1)
            return b"["+b",".join(emit(v, path+(i,)) for i, v in enumerate(value))+b"]"
        wire = encode(value)
        totals["metadata_and_framing"] += len(wire)
        return wire
    wire = emit(packet)
    if wire != encode(packet) or sum(totals.values()) != len(wire):
        raise ValueError("Byte partition does not match canonical serialization")
    return dict(totals), wire


def audit_wire(wire):
    receiver = Receiver(wire)
    packet = receiver.packet
    if receiver.format != "context":
        raise ValueError("Audit targets the context wire, not a different format")
    sizes, canonical_wire = partition(packet)
    if canonical_wire != wire:
        raise ValueError("Input is not canonical context wire; do not hide whitespace/BOM")
    previous, repeats = {}, Counter()
    prior_cells = set()
    for token in packet["tokens"]:
        state = token["state_end"]
        for k, c in state.items():
            repeats["state_cell_occurrences"] += 1
            if k in previous and encode(c) == encode(previous[k]):
                repeats["unchanged_full_cells"] += 1
                repeats["unchanged_full_cell_member_bytes"] += len(encode(k))+1+len(encode(c))
            elif k in previous and c["value"] == previous[k]["value"]:
                repeats["same_value_new_evidence_cells"] += 1
        local_history = [edge for row in token["events"] for edge in row["relations"]]
        for edge in token["relations"]:
            repeats["relation_cache_assertions"] += 1
            if edge in local_history:
                repeats["relation_cache_assertions_also_in_event_history"] += 1
                repeats["duplicate_relation_object_value_bytes"] += len(encode(edge))
        for row in token["events"]:
            e = row["event"]
            for field, before in row["before_known"].items():
                if before is not None:
                    repeats["nonempty_before_cells"] += 1
                    identity = (key(e["domain"], entity(e), field), encode(before))
                    if identity in prior_cells:
                        repeats["before_cells_already_in_prior_snapshot"] += 1
        for k, c in state.items():
            prior_cells.add((k, encode(c)))
        previous = state
    facts = receiver.canonical()
    recomputed = materialize(receiver.document, packet["catalog"])
    reconstructed_states = checkpoints(facts, packet["window_s"])
    return {"session_id": receiver.document["session_id"], "wire_bytes": len(wire), "sha256": hashlib.sha256(wire).hexdigest(),
            "partition_bytes": sizes, "repetition": dict(repeats),
            "derivability_checks": {
                "all_record_facts_before_and_relations_recreated_from_source_catalog_rules": recomputed == facts,
                "all_end_states_recreated_from_event_history": reconstructed_states == [
                    {k: t[k] for k in ("right_s", "state_end")} for t in packet["tokens"]],
                "all_relation_cache_assertions_found_in_local_history":
                    repeats["relation_cache_assertions"] == repeats["relation_cache_assertions_also_in_event_history"]}}


def run(directory, output):
    directory, output = Path(directory).resolve(), Path(output).resolve()
    if output.exists():
        raise FileExistsError(output)
    if directory == output or directory in output.parents:
        raise ValueError("Audit output must be outside adopted inputs")
    source_report_path = directory / "report.json"
    source = load_json(source_report_path.read_bytes())
    if source["schema"] != "scene-token-context/1" or source["provenance"] != "synthetic":
        raise ValueError("Only this synthetic context experiment is covered")
    cases = []
    for i, original in enumerate(source["cases"]):
        wire = (directory / str(i) / "context.json").read_bytes()
        row = audit_wire(wire)
        if row["wire_bytes"] != original["variants"]["context"]["wire_bytes"] or row["session_id"] != original["session_id"]:
            raise ValueError("Adopted report and wire disagree")
        cases.append(row)
    total, repeats = Counter(), Counter()
    for case in cases:
        total.update(case["partition_bytes"])
        repeats.update(case["repetition"])
    groups = {"state": total["state"], "events": total["events_source"]+total["events_undo"],
              "relations": total["relations_history"]+total["relations_cache"],
              "metadata_and_framing": total["metadata_and_framing"]}
    expected = source["summary"]["context"]["wire_bytes"]
    if sum(groups.values()) != expected:
        raise ValueError("Experiment total mismatch")
    report = {"schema": "context-payload-audit/1", "provenance": "synthetic", "source_directory": str(directory),
              "source_report_sha256": hashlib.sha256(source_report_path.read_bytes()).hexdigest(),
              "implementation_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "wire_bytes": expected, "groups_bytes": groups, "subgroups_bytes": dict(total),
              "groups_percent": {k: 100*v/expected for k, v in groups.items()},
              "repetition": dict(repeats), "cases": cases,
              "alternative_protocol_implemented": False, "omission_accuracy_experiment_completed": False}
    output.mkdir(parents=True, exist_ok=False)
    (output / "audit.json").write_bytes(encode(report))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    result = run(args.directory, args.output)
    print(encode({k: result[k] for k in ("wire_bytes", "groups_bytes", "groups_percent", "subgroups_bytes", "repetition")} ).decode())
