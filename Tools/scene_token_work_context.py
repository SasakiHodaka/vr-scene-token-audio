"""Restore a task and part together using explicit Scene Token evidence."""
import argparse
import sys
from pathlib import Path

from unity_observation_pipeline import Receiver, deliver, encode, key, load_json, present, produce, read_observations, state_roots


def work_relations(snapshot, task, part):
    return {rid: row for rid, row in snapshot["relations"].items()
            if row["kind"] == "uses_part" and row["source"] == task and row["target"] == part}


def state_queries(snapshot, task, part):
    queries = {"process": ("process", task, "state"),
               "part_position": ("object", part, "position"),
               "last_operation": ("operation", part, "last_action"),
               "connection": ("attachment", part, "connection")}
    connection = snapshot["state_end"].get(key(*queries["connection"]), {}).get("value") or {}
    target = connection.get("target_id")
    if connection.get("attached") and present(target):
        queries["target_position"] = ("object", target, "position")
    prefix = key("attachment", part, "observed_point:")[:-2]
    for address in sorted(snapshot["state_end"]):
        if address.startswith(prefix):
            domain, entity, field = load_json(address)
            queries[field] = (domain, entity, field)
    return queries


def restore(receiver, task, part):
    if not present(task) or not present(part):
        raise ValueError("Explicit task and part IDs are required")
    result = {"task_id": task, "part_id": part, "at_s": receiver.at}
    if not receiver.ready:
        return {**result, "status": "hold", "reason": "source-observation-gap", "evidence_ids": []}
    relations = work_relations(receiver.snapshot, task, part)
    active = [r for r in relations.values() if not r["retracted"]
              and (r["valid_until_s"] is None or receiver.at < r["valid_until_s"])]
    roots = sorted({r["evidence_id"] for r in (active or relations.values())})
    linked = bool(active) and all(root in receiver.evidence for root in roots)
    observations = {}
    for name, (domain, entity, field) in state_queries(receiver.snapshot, task, part).items():
        if name == "process" and not linked:
            continue
        answer = receiver.query(dict(kind="state", domain=domain, entity=entity, field=field))
        cell = receiver.snapshot["state_end"].get(key(domain, entity, field))
        observations[name] = {k: answer[k] for k in ("status", "value", "reason", "evidence_ids")}
        observations[name]["observed_at_s"] = cell["observed_at_s"] if cell else None
        if not answer["trace_complete"]:
            observations[name].update(status="unavailable", value=None, reason="observation-evidence-missing")
    reason = ("explicit-task-part-link" if linked else "work-link-evidence-missing" if active
              else "work-link-unobserved-or-inactive")
    used = set(roots)
    used.update(eid for observation in observations.values() for eid in observation["evidence_ids"])
    return {**result, "status": "known" if linked else "hold", "reason": reason,
            "evidence_ids": roots, "observations": observations,
            "evidence": {eid: receiver.evidence[eid] for eid in sorted(used) if eid in receiver.evidence}}


def project_context(delivery, task, part):
    """Retain the boundary and only the cells and roots needed by this question."""
    frame = delivery["tokens"][-1]
    source = frame["snapshot"]
    relations = work_relations(source, task, part)
    addresses = {key(*query) for query in state_queries(source, task, part).values()}
    states = {k: source["state_end"][k] for k in addresses if k in source["state_end"]}
    roots = {eid for cell in states.values() for eid in state_roots(cell)}
    roots.update(r["evidence_id"] for r in relations.values())
    snapshot = {**source, "state_end": states, "relations": relations, "process_states": {},
                "evidence": {eid: source["evidence"][eid] for eid in roots if eid in source["evidence"]}}
    # This projection represents only the requested boundary, including when that
    # boundary came from a delivery with complete history.
    boundary = frame["index"]
    return {**delivery, "tokens": [{**frame, "snapshot": snapshot, "events": []}],
            "delivery": {"contract": "W", "indices": [boundary], "at_s": boundary,
                         "lost": None, "retransmissions": 0}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("task")
    parser.add_argument("part")
    parser.add_argument("--at", type=int, help="Token boundary in seconds, defaults to final")
    args = parser.parse_args()
    packet = produce(read_observations(args.source), {})
    at = args.at if args.at is not None else len(packet["tokens"]) - 1
    projected = project_context(deliver(packet, "W", at), args.task, args.part)
    sys.stdout.buffer.write(encode(restore(Receiver(encode(projected)), args.task, args.part)) + b"\n")
