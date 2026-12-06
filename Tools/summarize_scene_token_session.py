"""Summarize auditable operational measurements from a closed Scene Token capture."""
import argparse
from hashlib import sha256
from pathlib import Path
from statistics import median

from scene_token_work_support import read_jsonl, training_examples, validate_config
from unity_observation_pipeline import encode, load_json, read_observations


def summarize(observations, decisions, presentations, knowledge=None):
    session, clock = (observations[0][field] for field in ("session_id", "clock_id"))
    if observations[0]["kind"] != "session_start" or observations[-1]["kind"] != "session_end":
        raise ValueError("Use a closed observation session")
    if any((e["session_id"], e["clock_id"]) != (session, clock) for e in (*decisions, *presentations)):
        raise ValueError("Evidence from another session or clock")
    if knowledge:
        knowledge = validate_config(knowledge)
        if knowledge["session_id"] != session:
            raise ValueError("Work knowledge belongs to another capture")
    gap_ids = [e["event_id"] for e in observations if e["kind"] == "gap"]
    attaches = [e for e in observations if e["kind"] == "operation" and e["action"] == "attach"]
    transcripts = [e for e in observations if e.get("action") == "speech_transcript"]
    source_ids = {r["event_id"] for r in observations}
    examples = training_examples(decisions, presentations)
    support_ids = {row["support_id"] for row in examples}
    if any(e["support_id"] not in support_ids for e in presentations):
        raise ValueError("A presentation has no matching support decision")
    episodes = []
    for episode in examples:
        roots = episode["decision"]["evidence_ids"]
        if set(roots) - source_ids:
            raise ValueError("A decision references observations outside the capture")
        presentation = episode["presentation"]
        followup = episode["observations_after_presentation"]
        command = episode.get("expert_command", {})
        approved_text = command.get("text")
        displayed = (presentation or {}).get("displayed_text") or ""
        matching_display = bool(approved_text and presentation and command.get("kind") == presentation.get("dialogue_action")
                                and (displayed == approved_text or displayed.endswith("\n" + approved_text)))
        episodes.append({"support_id": episode["support_id"], "status": episode["decision"]["status"],
                         "expert_instruction": approved_text, "approved_instruction_in_unity_log": matching_display,
                         "evidence_ids": roots, "presented_on_unity_clock_s":
                             presentation["unity_displayed_at_s"] if presentation else None,
                         "after_operation_ids": [e["event_id"] for e in followup if e["kind"] == "operation"],
                         "after_utterance_ids": [e["utterance_id"] for e in followup if e["kind"] == "speech"
                                                and e.get("action") == "start"],
                         "after_phase_ids": [e["event_id"] for e in followup if e["kind"] == "process"]})
    work = None
    if knowledge:
        transitions = [e for e in observations if e["kind"] == "process" and e["process_id"] == knowledge["task"]
                       and e.get("known") is True]
        started = next((e for e in transitions if e["process_state"] == "started"), None)
        finished = next((e for e in transitions if started and e["sequence"] > started["sequence"]
                         and e["process_state"] == "completed"), None)
        part_attaches = [e for e in attaches if e["object_id"] == knowledge["part"]]
        work = {"task": knowledge["task"], "part": knowledge["part"], "expected_target": knowledge["target"],
                "knowledge_basis": knowledge["basis"],
                "start_id": started["event_id"] if started else None,
                "completion_id": finished["event_id"] if finished else None,
                "observed_duration_s": (finished["observed_at_s"] - started["observed_at_s"]
                                        if started and finished and not gap_ids else None),
                "correct_target_attachment_ids": [e["event_id"] for e in part_attaches
                                                  if e.get("target_id") == knowledge["target"]],
                "other_observed_target_attachment_ids": [e["event_id"] for e in part_attaches
                    if e.get("target_id") not in (None, "", "unknown", "not_applicable", knowledge["target"])],
                "unknown_target_attachment_ids": [e["event_id"] for e in part_attaches
                    if e.get("target_id") in (None, "", "unknown", "not_applicable")]}
    linked = [episode["support_id"] for episode in episodes if work and work["completion_id"] and not gap_ids
              and episode["approved_instruction_in_unity_log"] and work["completion_id"] in episode["after_phase_ids"]
              and set(work["correct_target_attachment_ids"]) & set(episode["after_operation_ids"])]
    return {"schema": "scene-token-session-summary/1", "session_id": session, "clock_id": clock,
            "condition": observations[0].get("support_condition"), "execution_mode": observations[0]["execution_mode"],
            "observation_count": len(observations), "gap_ids": gap_ids, "attachment_events": len(attaches),
            "transcript_events": len(transcripts),
            "transcript_corrections": sum(e.get("action") == "speech_transcript_corrected" for e in observations),
            "support_decisions": len(episodes),
            "support_presented": sum(e["presented_on_unity_clock_s"] is not None for e in episodes),
            "work": work, "support": episodes, "linked_approval_display_attachment_and_completion": linked}


def aggregate(summaries):
    groups = {}
    seen = set()
    for row in summaries:
        condition = row["condition"]
        if row["schema"] != "scene-token-session-summary/1" or condition not in ("none", "baseline", "proposed"):
            raise ValueError("Use a session summary with one of the three study conditions")
        if row["session_id"] in seen:
            raise ValueError("Duplicate capture in comparison")
        seen.add(row["session_id"])
        groups.setdefault((row["execution_mode"], condition), []).append(row)
    result = []
    for (mode, condition), trials in sorted(groups.items()):
        eligible = [row["work"] for row in trials if row["work"] and not row["gap_ids"]]
        durations = [work["observed_duration_s"] for work in eligible if work["observed_duration_s"] is not None]
        result.append({"execution_mode": mode, "condition": condition, "captures": len(trials),
                       "capture_ids": [row["session_id"] for row in trials], "scoped_gap_free": len(eligible),
                       "recorded_started_and_completed": len(durations),
                       "median_observed_duration_s": median(durations) if durations else None,
                       "other_observed_target_attaches": sum(len(work["other_observed_target_attachment_ids"])
                                                             for work in eligible),
                       "unknown_target_attaches": sum(len(work["unknown_target_attachment_ids"])
                                                      for work in eligible)})
    return {"schema": "scene-token-condition-summary/1", "groups": result}


def learner_history(summaries, assignments):
    """Group observed outcomes by pseudonymous learner and task."""
    if not isinstance(assignments, dict):
        raise ValueError("Learner assignments must map session IDs to pseudonyms")
    aggregate(summaries)  # Validate session summaries and reject duplicate captures.
    if set(assignments) != {row["session_id"] for row in summaries}:
        raise ValueError("Learner assignments must match the supplied sessions")
    groups = {}
    for row in summaries:
        session = row["session_id"]
        learner = assignments[session]
        if not isinstance(learner, str) or not learner.strip() or len(learner) > 128:
            raise ValueError("A bounded learner pseudonym is required")
        work = row["work"]
        task = work["task"] if work else None
        mode, condition = row["execution_mode"], row["condition"]
        group = groups.setdefault((learner, task, mode, condition), {
            "learner": learner, "task": task, "execution_mode": mode, "condition": condition,
            "sessions": [], "scoped_gap_free": 0, "eligible_started": 0,
            "observed_completed": 0, "incorrect_target_attachments": 0,
            "unknown_target_attachments": 0, "support_presented": 0,
        })
        group["sessions"].append(session)
        group["support_presented"] += row["support_presented"]
        if work and not row["gap_ids"]:
            group["scoped_gap_free"] += 1
            group["eligible_started"] += work["start_id"] is not None
            group["observed_completed"] += work["completion_id"] is not None
            group["incorrect_target_attachments"] += len(work["other_observed_target_attachment_ids"])
            group["unknown_target_attachments"] += len(work["unknown_target_attachment_ids"])
    for group in groups.values():
        started = group["eligible_started"]
        group["observed_completion_rate"] = group["observed_completed"] / started if started else None
    return {"schema": "scene-token-learner-history/1", "groups": list(groups.values())}


def assess_skill(history, criteria):
    """Apply declared thresholds and retain any expert correction alongside the estimate."""
    minimum = criteria["minimum_started"]
    rate = criteria["completion_rate_threshold"]
    error_limit = criteria["maximum_other_target_attachments"]
    if (type(minimum) is not int or minimum < 1 or type(rate) not in (int, float) or not 0 <= rate <= 1
            or type(error_limit) is not int or error_limit < 0):
        raise ValueError("Invalid proficiency criteria")
    scope = ("learner", "task", "execution_mode", "condition")
    groups = {tuple(group[field] for field in scope): group for group in history["groups"]}
    overrides = {}
    for item in criteria.get("overrides", []):
        identity = tuple(item[field] for field in scope)
        if (identity not in groups or identity in overrides or item["level"] not in ("unknown", "novice", "experienced")
                or not isinstance(item.get("reason"), str) or not item["reason"].strip()):
            raise ValueError("Invalid or duplicate expert correction")
        overrides[identity] = {"level": item["level"], "reason": item["reason"]}
    for identity, group in groups.items():
        level = "unknown"
        if group["eligible_started"] >= minimum:
            level = ("experienced" if group["observed_completion_rate"] >= rate
                     and group["incorrect_target_attachments"] <= error_limit else "novice")
        override = overrides.get(identity)
        group["skill_assessment"] = {"estimated_level": level, "expert_correction": override,
                                     "effective_level": override["level"] if override else level}
    history["skill_criteria"] = {key: criteria[key] for key in
                                 ("minimum_started", "completion_rate_threshold", "maximum_other_target_attachments")}
    return history


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--knowledge", type=Path)
    parser.add_argument("--events", type=Path, action="append", default=[])
    parser.add_argument("--presentations", type=Path)
    parser.add_argument("--aggregate", nargs="*", type=Path, metavar="SUMMARY",
                        help="Treat the first input and these inputs as session summaries")
    parser.add_argument("--learner-assignments", type=Path,
                        help="With --aggregate, map session IDs to learner pseudonyms")
    parser.add_argument("--skill-criteria", type=Path, help="Declared thresholds and optional expert corrections")
    args = parser.parse_args()
    if args.skill_criteria and not (args.aggregate is not None and args.learner_assignments):
        parser.error("Skill criteria require aggregation with learner assignments")
    try:
        if args.aggregate is not None:
            if args.events or args.presentations or args.knowledge:
                parser.error("Aggregate requires session summaries only")
            paths = [args.log, *args.aggregate]
            summaries = [load_json(path.read_bytes()) for path in paths]
            if args.learner_assignments:
                result = learner_history(summaries, load_json(args.learner_assignments.read_bytes()))
                paths.append(args.learner_assignments)
                if args.skill_criteria:
                    result = assess_skill(result, load_json(args.skill_criteria.read_bytes()))
                    paths.append(args.skill_criteria)
            else:
                result = aggregate(summaries)
        else:
            if args.learner_assignments:
                parser.error("Learner assignments require --aggregate")
            observations = read_observations(args.log)
            events = [row for path in args.events for row in read_jsonl(path)]
            displays = read_jsonl(args.presentations) if args.presentations else []
            result = summarize(observations, events, displays,
                               load_json(args.knowledge.read_bytes()) if args.knowledge else None)
            paths = [args.log, *args.events, *filter(None, (args.presentations, args.knowledge))]
        result["sources"] = [{"file": path.name, "sha256": sha256(path.read_bytes()).hexdigest()} for path in paths]
        with args.output.open("xb") as stream:
            stream.write(encode(result) + b"\n")
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
