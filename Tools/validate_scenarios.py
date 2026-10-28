"""Validate design scenarios without invoking selectors or modifying input files."""
import argparse
import copy
import datetime
import json
import math
from pathlib import Path


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def validate(data):
    try:
        return _validate(data)
    except (TypeError, KeyError, AttributeError, RecursionError) as exc:
        return finish({}, [dict(level="ERROR", scenario_id=None, code="SCHEMA_TYPE",
                                reason=f"Malformed nested data: {exc}")], [])


def _validate(data):
    issues = []

    def add(level, case, code, reason):
        issues.append(dict(level=level, scenario_id=case, code=code, reason=reason))

    def error(case, code, reason):
        add("ERROR", case, code, reason)

    if not isinstance(data, dict) or data.get("schema_version") != "1.0":
        error(None, "SCHEMA", "Expected object with schema_version 1.0.")
        return finish(data, issues, [])
    participants = data.get("participants")
    processes = data.get("processes")
    scenarios = data.get("scenarios")
    if (not isinstance(participants, list) or len(participants) < 2
            or not all(nonempty(p) for p in participants)
            or len(set(participants)) != len(participants)):
        error(None, "PARTICIPANTS", "At least two unique participant IDs required.")
    if not isinstance(processes, list) or not processes:
        error(None, "PROCESSES", "Nonempty process definitions required.")
    if not isinstance(scenarios, list) or not scenarios:
        error(None, "SCENARIOS", "Nonempty scenarios required.")
    if issues:
        return finish(data, issues, [])
    people = set(participants)
    graph = {}
    for p in processes:
        if (not isinstance(p, dict) or not nonempty(p.get("id"))
                or not isinstance(p.get("prerequisites"), list)
                or not all(nonempty(x) for x in p["prerequisites"])):
            error(None, "PROCESS_SCHEMA", "Each process needs an ID and prerequisite IDs.")
            continue
        if p["id"] in graph or len(set(p["prerequisites"])) != len(p["prerequisites"]):
            error(None, "DUPLICATE_PROCESS", "Duplicate process or prerequisite.")
        graph[p["id"]] = p["prerequisites"]
    for pid, parents in graph.items():
        if any(parent not in graph for parent in parents):
            error(None, "PROCESS_REFERENCE", f"Unknown prerequisite of {pid}.")
    visiting, visited = set(), set()

    def visit(pid):
        if pid in visiting:
            return False
        if pid in visited:
            return True
        visiting.add(pid)
        valid = all(visit(p) for p in graph[pid])
        visiting.remove(pid)
        visited.add(pid)
        return valid

    if not issues and not all(visit(pid) for pid in graph):
        error(None, "PROCESS_CYCLE", "Dependency graph contains a cycle.")
    ids = [s.get("id") if isinstance(s, dict) else None for s in scenarios]
    if not all(nonempty(sid) for sid in ids) or len(set(ids)) != len(ids):
        error(None, "SCENARIO_ID", "Scenario IDs must be nonempty and unique.")
    if issues:
        return finish(data, issues, [])
    eligible = []
    for case in scenarios:
        sid = case["id"]
        start = len(issues)
        if case.get("category") not in ("rule", "semantic", "emergency"):
            error(sid, "CATEGORY", "Unknown scenario category.")
        snapshot = case.get("snapshot")
        if not isinstance(snapshot, dict) or set(snapshot) != set(graph):
            error(sid, "SNAPSHOT", "Snapshot must cover exactly all process IDs.")
            snapshot = {}
        for pid, state in snapshot.items():
            if (not isinstance(state, dict) or state.get("assignee") not in people
                    or state.get("state") not in ("Pending", "InProgress", "Completed", "Blocked")):
                error(sid, "PROCESS_STATE", f"Invalid state/assignee for {pid}.")
        snapshot_valid = not any(i["level"] == "ERROR" for i in issues[start:])
        events = case.get("events")
        event_ids, event_times = set(), {}
        current = copy.deepcopy(snapshot)

        def check_order():
            for pid, state in current.items():
                if state["state"] in ("InProgress", "Completed"):
                    if any(current[parent]["state"] != "Completed" for parent in graph[pid]):
                        error(sid, "PROCESS_ORDER", f"{pid} has an incomplete prerequisite.")

        if snapshot_valid:
            check_order()
        if not isinstance(events, list) or not events:
            error(sid, "EVENTS", "Nonempty event list required.")
            events = []
        last_time = -1
        for event in events:
            if not isinstance(event, dict) or not nonempty(event.get("id")):
                error(sid, "EVENT_SCHEMA", "Event object with ID required.")
                continue
            eid = event["id"]
            if eid in event_ids:
                error(sid, "EVENT_ID", f"Duplicate event {eid}.")
            event_ids.add(eid)
            time = event.get("at_s")
            if time is None:
                add("WARNING", sid, "EVENT_TIME_PENDING", f"Time for {eid} is not fixed.")
            elif not number(time) or time < last_time:
                error(sid, "EVENT_TIME", f"Invalid/nonchronological time for {eid}.")
            else:
                event_times[eid] = time
                last_time = time
            kind = event.get("kind")
            if kind not in ("speech", "observation", "assignment", "state_change", "action"):
                error(sid, "EVENT_KIND", f"Unknown event kind for {eid}.")
            if not nonempty(event.get("description")):
                error(sid, "EVENT_REASON", f"Missing description for {eid}.")
            actor = event.get("actor")
            if actor not in people and not (actor == "system" and kind == "observation"):
                error(sid, "ACTOR", f"Unknown actor for {eid}.")
            target = event.get("process_id")
            if target is not None and target not in graph:
                error(sid, "TARGET", f"Unknown process for {eid}.")
            if kind == "speech" and not nonempty(event.get("text")):
                error(sid, "SPEECH", f"Speech text required for {eid}.")
            if kind in ("assignment", "state_change"):
                if not snapshot_valid or target not in current:
                    error(sid, "TRANSITION", f"Cannot apply {eid} without valid target/snapshot.")
                    continue
                if kind == "assignment":
                    if event.get("assignee") not in people:
                        error(sid, "ASSIGNMENT", f"Unknown new assignee for {eid}.")
                    else:
                        current[target]["assignee"] = event["assignee"]
                elif (event.get("before") != current[target]["state"]
                      or event.get("after") not in ("Pending", "InProgress", "Completed", "Blocked")):
                    error(sid, "TRANSITION", f"State transition mismatch for {eid}.")
                else:
                    current[target]["state"] = event["after"]
                    invalidated = event.get("invalidate", [])
                    if not isinstance(invalidated, list) or not all(p in graph for p in invalidated):
                        error(sid, "INVALIDATION", f"Unknown invalidation target for {eid}.")
                    else:
                        for pid in invalidated:
                            ancestors = set()
                            def collect_parents(process):
                                for parent in graph[process]:
                                    if parent not in ancestors:
                                        ancestors.add(parent)
                                        collect_parents(parent)
                            collect_parents(pid)
                            if target not in ancestors:
                                error(sid, "INVALIDATION", f"{pid} is not downstream of {target}.")
                            else:
                                current[pid]["state"] = "Pending"
                    check_order()
        label = case.get("label")
        if not isinstance(label, dict):
            error(sid, "LABEL", "Label object required.")
            label = {}
        recipients = label.get("recipients")
        if recipients is not None and (not isinstance(recipients, list)
                or not all(isinstance(p, str) and p in people for p in recipients)
                or len(set(recipients)) != len(recipients)):
            error(sid, "RECIPIENTS", "Recipients must be unique participant IDs or null.")
            recipients = None
        if label.get("basis") not in ("task_use", "future_trajectory", "insufficient_information"):
            error(sid, "LABEL_BASIS", "Explicit label basis required.")
        if not nonempty(label.get("rationale")):
            error(sid, "LABEL_REASON", "Independent label rationale required.")
        actions = label.get("actions")
        if not isinstance(actions, list):
            error(sid, "ACTIONS", "Action list required.")
            actions = []
        action_people = set()
        for action in actions:
            if (not isinstance(action, dict) or action.get("actor") not in people
                    or not nonempty(action.get("description"))):
                error(sid, "ACTION", "Each action needs a known actor and description.")
            else:
                action_people.add(action["actor"])
        if recipients and not set(recipients).issubset(action_people):
            error(sid, "ACTION_COVERAGE", "Every required recipient needs a justified action.")
        source = next((e for e in events if isinstance(e, dict) and e.get("id") == label.get("source_event")), None)
        if source is None:
            error(sid, "LABEL_SOURCE", "Label must reference its source event.")
        if (recipients and source and source.get("kind") == "speech"
                and source.get("actor") in recipients):
            error(sid, "SELF_RECIPIENT", "Speaker is excluded from human utterance recipients.")
        for eid in label.get("evidence_events", []) if isinstance(label.get("evidence_events"), list) else [None]:
            if eid not in event_ids:
                error(sid, "EVIDENCE", "Unknown evidence event.")
        if not isinstance(label.get("evidence_events"), list) or not label.get("evidence_events"):
            error(sid, "EVIDENCE", "Evidence event references required.")
        deadline = case.get("deadline")
        if not isinstance(deadline, dict) or deadline.get("kind") not in ("none", "before_event", "budget", "unresolved"):
            error(sid, "DEADLINE", "Valid deadline object required.")
            deadline = {}
        if not nonempty(deadline.get("rationale")):
            error(sid, "DEADLINE_REASON", "Deadline rationale required.")
        if deadline.get("kind") in ("before_event", "budget"):
            origin = deadline.get("origin_event")
            due = deadline.get("at_s")
            if origin not in event_ids:
                error(sid, "DEADLINE_REFERENCE", "Unknown deadline origin event.")
            if due is None:
                add("WARNING", sid, "DEADLINE_PENDING", "Numeric deadline is not fixed.")
            elif not number(due) or (origin in event_times and due <= event_times[origin]):
                error(sid, "DEADLINE_TIME", "Deadline must be finite and later than origin.")
            if deadline.get("kind") == "before_event":
                target_event = deadline.get("target_event")
                if target_event not in event_ids:
                    error(sid, "DEADLINE_REFERENCE", "Unknown deadline target event.")
                elif due is not None and target_event in event_times and due != event_times[target_event]:
                    error(sid, "DEADLINE_TIME", "Deadline must match the scripted target event.")
        review = case.get("review")
        if not isinstance(review, dict) or review.get("status") not in ("draft", "reviewed", "rejected"):
            error(sid, "REVIEW", "Explicit review status required.")
            review = {}
        if review.get("status") == "reviewed":
            for field in ("reviewer", "date", "rationale"):
                if not nonempty(review.get(field)):
                    error(sid, "REVIEW_EVIDENCE", f"Reviewed label needs {field}.")
            try:
                datetime.date.fromisoformat(review.get("date", ""))
            except (TypeError, ValueError):
                error(sid, "REVIEW_DATE", "Review date must be an ISO calendar date.")
        else:
            add("WARNING", sid, "UNREVIEWED", "Scenario is not approved for evaluation.")
        if recipients is None or label.get("basis") != "task_use":
            add("WARNING", sid, "NON_BINARY_LABEL", "Unresolved/non-task-use label excluded from recipient evaluation.")
        if deadline.get("kind") == "unresolved":
            add("WARNING", sid, "DEADLINE_PENDING", "Deadline policy unresolved.")
        case_issues = issues[start:]
        if not case_issues:
            add("PASS", sid, "VALID", "Structurally valid and reviewed for recipient evaluation.")
            eligible.append(copy.deepcopy(case))
        elif not any(i["level"] == "ERROR" for i in case_issues):
            add("PASS", sid, "STRUCTURE_VALID", "Structural checks passed; warnings prevent evaluation export.")
    return finish(data, issues, eligible)


def finish(data, issues, eligible):
    return {
        "status": "ERROR" if any(i["level"] == "ERROR" for i in issues) else
                  "WARNING" if any(i["level"] == "WARNING" for i in issues) else "PASS",
        "issues": issues,
        "eligible_count": len(eligible),
        "evaluation_data": {
            "schema_version": "1.0",
            "format": "validated-design-scenarios-not-unity-replay",
            "participants": copy.deepcopy(data.get("participants", [])) if isinstance(data, dict) else [],
            "processes": copy.deepcopy(data.get("processes", [])) if isinstance(data, dict) else [],
            "scenarios": eligible,
        },
    }


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Duplicate JSON key: {key}")
        obj[key] = value
    return obj


def reject_constant(value):
    raise ValueError(f"Nonstandard JSON constant: {value}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--eligible-output", type=Path)
    args = parser.parse_args()
    paths = [p.resolve() for p in (args.input, args.report, args.eligible_output) if p is not None]
    if len(set(paths)) != len(paths):
        parser.error("Input, report and eligible output must have different paths.")
    try:
        data = json.loads(args.input.read_text(encoding="utf-8-sig"),
                          object_pairs_hook=unique_object, parse_constant=reject_constant)
        result = validate(data)
    except (OSError, ValueError, RecursionError) as exc:
        result = finish({}, [dict(level="ERROR", scenario_id=None, code="INPUT", reason=str(exc))], [])
    for path, content in ((args.report, result), (args.eligible_output, result["evaluation_data"])):
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts = {level: sum(i["level"] == level for i in result["issues"]) for level in ("ERROR", "WARNING", "PASS")}
    print(json.dumps(dict(status=result["status"], counts=counts, eligible_count=result["eligible_count"])))
    return 1 if result["status"] == "ERROR" else 0


if __name__ == "__main__":
    raise SystemExit(main())
