"""Evaluate a non-audio work Token against saved observation records."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from math import ceil
from pathlib import Path
from time import perf_counter_ns

from scene_token_composition_view import judgment, project
from scene_token_work_context import project_context, restore as restore_work_context
from unity_observation_pipeline import Receiver, deliver, encode, present, produce, read_observations


WORK_FIELDS = {"space", "operation", "work", "history"}
REQUIRED = {"position": {"space"}, "progress": {"work"},
            "connection": {"work"}, "operations": {"operation", "history"}}
OPERATION_FIELDS = ("action", "object_id", "target_id", "observed_at_s")


def observed_connections(records):
    """Reference fold over raw connection reports, independent of Token cells."""
    snapshots = {("attachment_point", "attachment_snapshot"), ("sdk_connection_snapshot", "attached_snapshot"),
                 ("sdk_connection_snapshot", "unattached_snapshot"), ("explicit_connection_marker", "unattached_snapshot")}
    connections, point_reports = {}, defaultdict(dict)
    multiple = set()
    for row in records:
        kind, action, part = row["kind"], row.get("action"), row.get("object_id")
        callback = kind == "operation" and action in {"attach", "detach"}
        snapshot = kind == "native" and (row.get("source"), action) in snapshots and row.get("known") is True
        if not present(part) or not (callback or snapshot):
            continue
        attached = action in {"attach", "attached_snapshot", "attachment_snapshot"}
        target = row.get("target_id")
        target = target if present(target) else None
        if snapshot and attached and target is None:
            continue
        if (row.get("source"), action) == ("attachment_point", "attachment_snapshot"):
            point = next((item[6:] for item in (row.get("evidence_note") or "").split(";")
                          if item.startswith("point=")), None)
            if present(point):
                point_reports[part][point] = (target, row["event_id"])
                reports = point_reports[part].values()
                if len({value for value, _ in reports}) > 1:
                    connections[part] = row, None, [eid for _, eid in reports]
                    multiple.add(part)
                    continue
        _, before, earlier = connections.get(part, (None, None, []))
        event_ids = [row["event_id"]]
        report = {"attached": attached, "target_id": target if attached else None}
        if snapshot:
            contradicts_previous = before is not None and (
                before["attached"] != attached or (attached and before["target_id"] not in (None, target)))
            conflicts = (bool(earlier) and before is None and part not in multiple) or contradicts_previous
        else:
            conflicts = not attached and target is not None and before is not None and (
                before["attached"] and before["target_id"] not in (None, target))
        if conflicts:
            report = None
            event_ids.extend(earlier)
        multiple.discard(part)
        connections[part] = row, report, event_ids
    return connections


def cases_from_observations(records):
    # One latest explicitly observed position, phase and connection per subject.
    states, operations = {}, defaultdict(list)
    connections = observed_connections(records)
    for row in records:
        kind = row["kind"]
        part, task = row.get("object_id"), row.get("process_id")
        if kind == "pose" and present(part):
            states["position", part] = (row, row["position"])
        elif kind == "process":
            states["progress", task] = (row, row["process_state"] if row["known"] else None)
        elif kind == "operation":
            operations[part].append(row)

    end = ceil(records[-1]["observed_at_s"])
    for (question, entity), (row, value) in sorted(states.items()):
        yield question, entity, ceil(row["observed_at_s"]), value, [row["event_id"]]
    for part, (row, value, roots) in sorted(connections.items()):
        yield "connection", part, ceil(row["observed_at_s"]), value, roots
    for part, rows in sorted(operations.items()):
        yield ("operations", part, end, [{k: row.get(k) for k in OPERATION_FIELDS} for row in rows],
               [row["event_id"] for row in rows])
    for part in sorted(operations):
        if part not in connections:
            yield "connection", part, end, None, []


def restore(receiver, question, entity, fields):
    if question == "connection":
        if "work" not in fields:
            return {"status": "hold", "value": None, "evidence_ids": [], "reason": "missing-content:work"}
        answer = receiver.query({"kind": "state", "domain": "attachment",
                                 "entity": entity, "field": "connection"})
        status = "known" if answer["status"] == "known" and answer["trace_complete"] else "hold"
        return {**answer, "status": status, "value": answer["value"] if status == "known" else None}
    return judgment(receiver, {"question": question, "task" if question == "progress" else "part": entity}, fields)


def evaluate_work_links(records, packet):
    """Compare work-context projection and membership against raw declarations."""
    tasks, parts, links = set(), set(), {}
    for row in records:
        if row["kind"] == "process":
            tasks.add(row["process_id"])
        elif row["kind"] == "operation":
            parts.add(row["object_id"])
        elif row["kind"] == "relation" and row.get("action") == "retract":
            links.pop(row["relation_id"], None)
        elif row["kind"] == "relation" and row.get("relation_kind") == "uses_part":
            links.pop(row["relation_id"], None)
            if row.get("known") is True and present(row.get("target_id")):
                links[row["relation_id"]] = row
    tasks.update(row["subject_id"] for row in links.values())
    parts.update(row["target_id"] for row in links.values())
    expected = defaultdict(set)
    for row in links.values():
        expected[row["subject_id"], row["target_id"]].add(row["event_id"])
    boundary = len(packet["tokens"]) - 1
    delivery = deliver(packet, "W", boundary)
    full_work = project(delivery, WORK_FIELDS)
    snapshot = full_work["tokens"][0]["snapshot"]
    source = delivery["tokens"][0]["snapshot"]
    snapshot["relations"] = {rid: link for rid, link in source["relations"].items()
                             if link["kind"] == "uses_part"}
    for link in snapshot["relations"].values():
        root = link["evidence_id"]
        snapshot["evidence"][root] = source["evidence"][root]
    baseline = encode(full_work)
    receiver = Receiver(baseline)
    cases = []
    for task in sorted(tasks):
        for part in sorted(parts):
            roots = expected.get((task, part), set())
            reference = restore_work_context(receiver, task, part)
            selected = encode(project_context(delivery, task, part))
            answer = restore_work_context(Receiver(selected), task, part)
            membership_correct = (answer["status"] == "known") == bool(roots)
            if roots:
                membership_correct = membership_correct and set(answer["evidence_ids"]) == roots
            cases.append({"task": task, "part": part, "expected_link_roots": sorted(roots),
                          "membership_correct": membership_correct, "same_as_work_snapshot": answer == reference,
                          "baseline_bytes": len(baseline), "selected_bytes": len(selected), "answer": answer})
    return cases


def evaluate(records):
    if records[-1]["kind"] != "session_end" or any(r["kind"] == "gap" for r in records):
        raise ValueError("Expected a closed capture without declared gaps for source-log scoring")
    started = perf_counter_ns()
    packet = produce(records, {})
    token_generation_ms = (perf_counter_ns() - started) / 1e6
    rows = []
    for question, entity, at, value, roots in cases_from_observations(records):
        for condition in ("F", "W", "R"):
            delivery = deliver(packet, condition, at)
            if delivery is None:
                continue
            for name, fields in (("space", {"space"}), ("space-operation", {"space", "operation", "history"}),
                                 ("work-profile", WORK_FIELDS), ("purpose-selected", REQUIRED[question])):
                started = perf_counter_ns()
                wire = encode(project(delivery, fields))
                projected_ns = perf_counter_ns() - started
                receiver = Receiver(wire)
                answer = restore(receiver, question, entity, fields)
                restored_ns = perf_counter_ns() - started - projected_ns
                answerable = value is not None and (question != "operations" or condition == "F" or at == 0)
                if answer["status"] == "known":
                    correct = answerable and answer["value"] == value and set(roots) <= set(answer["evidence_ids"])
                    score = "correct" if correct else "wrong"
                else:
                    score = "missing" if answerable else "expected-hold"
                    if not answerable and REQUIRED[question] <= fields and question != "operations" and (
                            not set(roots) <= set(answer["evidence_ids"])):
                        score = "wrong"
                rows.append(dict(question=question, entity=entity, at_s=at, condition=condition, profile=name,
                                 score=score, expected_value=value, expected_ids=roots, answer=answer,
                                 bytes=len(wire), projection_ns=projected_ns, restore_query_ns=restored_ns))
    groups = defaultdict(Counter)
    for row in rows:
        group = groups[row["condition"], row["profile"], row["question"]]
        group[row["score"]] += 1
        group["bytes"] += row["bytes"]
    return {"session_id": records[0]["session_id"], "coordinate_frame": records[0]["coordinate_frame"],
            "token_generation_ms": token_generation_ms, "token_count": len(packet["tokens"]),
            "oracle": "saved observations; no independent ground truth", "work_links": evaluate_work_links(records, packet),
            "summary": [dict(condition=c, profile=p, question=q, **counts)
                        for (c, p, q), counts in sorted(groups.items())], "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = evaluate(read_observations(args.source))
    report["source_sha256"] = sha256(args.source.read_bytes()).hexdigest()
    with args.output.open("xb") as output:
        output.write(encode(report))
