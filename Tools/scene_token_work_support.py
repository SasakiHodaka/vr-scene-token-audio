"""One-stage assembly support through a projected Scene Token."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from datetime import datetime, timezone
from hashlib import sha256
import math
from pathlib import Path
from time import monotonic, perf_counter_ns, sleep
from uuid import UUID, uuid4

from relation_scene_token import select
from scene_token_composition_view import project, purpose_fields, variants
from scene_token_coach import approve, auto_reply, authorized, presentation, snapshot as coach_snapshot
from scene_token_learning import context_key, load_policy
from scene_token_support_dialogue import FIELDS as DIALOGUE_FIELDS, apply_action, call_model, context, model_job
from unity_observation_pipeline import (
    TOKEN, ObservationTokenBuilder, ObservationValidation, Receiver, deliver, encode,
    key, load_json, present, produce, read_observations,
)

PURPOSE = "guide-attachment"
SUPPORT_SCHEMA = "scene-token-work-support/1"


def validate_config(config):
    fields = ("task", "task_label", "part", "part_label", "target", "target_label", "basis")
    if not all(present(config.get(name)) for name in fields):
        raise ValueError("Confirm task, part, socket, labels and knowledge provenance for this session")
    if len({config[k] for k in ("task", "part", "target")}) != 3:
        raise ValueError("Task, part and socket must have distinct identities")
    if not present(config.get("session_id")):
        raise ValueError("A capture session ID is required")
    skill = config.get("skill_assessment")
    if skill is not None and (not isinstance(skill, dict)
                              or skill.get("level") not in ("unknown", "novice", "experienced")
                              or not present(skill.get("basis"))):
        raise ValueError("A reviewed skill level and its basis are required")
    return config


def choose_compositions():
    for name, fields, selection in variants("progress", "W"):
        if name in {"C5", "C6"}:
            space, _ = purpose_fields("position", "W")
            fields = fields | space | {"tracking", "relations"}
            selection = {**selection, "reason": "current-phase-and-connection+phase-part-relation+fresh-poses"}
        yield name, fields, selection


def decision(wire, config):
    """Read only the wire Token and the fixed, explicitly confirmed work knowledge."""
    receiver = Receiver(wire)
    config = validate_config(config)
    phase_id, part_id, target_id = (config[k] for k in ("task", "part", "target"))
    ids = set()
    value = {"task": phase_id, "task_label": config["task_label"], "phase": None}

    def reply(status, reason, **details):
        records = {i: receiver.evidence[i] for i in sorted(ids) if i in receiver.evidence}
        if status in {"guide", "complete"} and len(records) != len(ids):
            status, reason, details = "hold", "root-record-missing", {}
        return {**value, **details, "status": status, "reason": reason,
                "evidence_ids": sorted(ids), "evidence_records": records,
                "knowledge_sha256": sha256(encode(config)).hexdigest(), "knowledge_basis": config["basis"]}

    if config["session_id"] != receiver.meta["session_id"]:
        return reply("hold", "session-mismatch")
    if receiver.meta.get("support_condition") in ("none", "baseline"):
        return reply("hold", "condition-without-support")
    if not receiver.ready:
        return reply("hold", "source-observation-gap")
    if receiver.meta["coordinate_frame"] != "unity_world":
        return reply("hold", "unsupported-coordinate-frame")
    phase = receiver.query({"kind": "state", "domain": "process", "entity": phase_id, "field": "state"})
    ids.update(phase["evidence_ids"])
    if phase["status"] != "known":
        return reply("hold", "phase-" + phase["reason"])
    value["phase"] = phase["value"]
    if phase["value"] == "completed":
        return reply("complete", "sdk-phase-completed")
    if phase["value"] != "started":
        return reply("hold", "phase-not-active")
    relation = select(receiver.snapshot, "uses_part", phase_id, receiver.at)
    ids.update(relation["evidence_ids"])
    if relation["status"] == "ambiguous" and config.get("basis") == "verified project catalog + live SDK identities":
        matching = [r for r in receiver.snapshot["relations"].values() if r["kind"] == "uses_part"
                    and r["source"] == phase_id and r["target"] == part_id and not r["retracted"]
                    and (r["valid_until_s"] is None or receiver.at < r["valid_until_s"])]
        if len(matching) == 1:
            relation = {"status": "known", "value": part_id}
    if relation["status"] != "known":
        return reply("hold", "phase-part-" + relation["reason"])
    if relation["value"] != part_id:
        return reply("hold", "part-differs-from-confirmed-work-knowledge")
    value.update(part=part_id, part_label=config["part_label"])
    connection = receiver.query({"kind": "state", "domain": "attachment", "entity": part_id, "field": "connection"})
    ids.update(connection["evidence_ids"])
    if connection["status"] != "known":
        return reply("hold", "connection-" + connection["reason"])
    if connection["value"]["attached"]:
        if connection["value"]["target_id"] == target_id:
            return reply("hold", "installed-at-target-awaiting-phase-completion")
        return reply("hold", "unexpected-or-unknown-attachment-target")
    poses = {}
    for name, entity in (("part_position", part_id), ("target_position", target_id)):
        pose = receiver.query({"kind": "state", "domain": "object", "entity": entity, "field": "position"})
        ids.update(pose["evidence_ids"])
        if pose["status"] != "known":
            return reply("hold", name + "-" + pose["reason"])
        cell = receiver.snapshot["state_end"][key("object", entity, "position")]
        if receiver.at - cell["observed_at_s"] > 1.5:
            return reply("hold", name + "-stale")
        point = pose["value"]
        if not isinstance(point, dict) or set(point) != {"x", "y", "z"} or not all(
            type(coordinate) in (float, int) and math.isfinite(coordinate) for coordinate in point.values()
        ):
            return reply("hold", name + "-invalid")
        poses[name] = point
    rotations = []
    for entity in (part_id, target_id):
        rotation = receiver.query({"kind": "state", "domain": "object", "entity": entity, "field": "rotation"})
        ids.update(rotation["evidence_ids"])
        if rotation["status"] != "known":
            return reply("hold", "rotation-" + rotation["reason"])
        cell = receiver.snapshot["state_end"].get(key("object", entity, "rotation"))
        if cell is None or receiver.at - cell["observed_at_s"] > 1.5:
            return reply("hold", "rotation-stale")
        rotation_value = rotation["value"]
        if not isinstance(rotation_value, dict) or set(rotation_value) != {"x", "y", "z", "w"} or not all(
            type(coordinate) in (float, int) and math.isfinite(coordinate) for coordinate in rotation_value.values()
        ):
            return reply("hold", "rotation-invalid")
        norm = math.sqrt(sum(float(component) ** 2 for component in rotation_value.values()))
        if norm < 1e-6 or abs(norm - 1.0) > .02:
            return reply("hold", "rotation-invalid")
        rotations.append({axis: float(component) / norm for axis, component in rotation_value.items()})
    poses["part_rotation"], poses["target_rotation"] = rotations
    return reply("guide", "qualified-attachment-guidance", target=target_id,
                 target_label=config["target_label"], has_positions=True, **poses)


def evaluate(token, config, profile):
    name, fields, selection = profile
    start = perf_counter_ns()
    payload = project(token, fields)
    wire = encode(payload)
    answer = decision(wire, config)
    elapsed = perf_counter_ns() - start
    return {"composition": name, "fields": sorted(fields), "selection": selection, "token": payload,
            "decision": answer, "token_bytes": len(wire), "elapsed_ns": elapsed}


def compare(records, config, cases):
    packet = produce(records, {})
    rows = []
    for case in cases:
        token = deliver(packet, "W", case["at"])
        expected = case["expected"]
        for profile in choose_compositions():
            row = evaluate(token, config, profile)
            answer = row["decision"]
            status, wanted = answer["status"], expected["status"]
            result = ("correct" if status == wanted and answer.get("target") == expected.get("target") and
                      set(expected.get("roots", ())) <= set(answer["evidence_ids"]) else
                      "unexpected-hold" if status == "hold" and wanted != "hold" else "wrong")
            rows.append({"case": case["id"], "at": case["at"], "score": result, **row})
    return rows


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def append_event(stream, event):
    stream.write(encode(event) + b"\n")
    stream.flush()


def publish(path, message):
    temp = path.with_name(path.name + "." + uuid4().hex + ".tmp")
    try:
        temp.write_bytes(encode(message))
        for attempt in range(6):
            try:
                temp.replace(path)
                break
            except PermissionError:
                if attempt == 5:
                    raise
                sleep(.01)
    finally:
        temp.unlink(missing_ok=True)


class LiveWindows:
    """Reduce complete log lines at periodic boundaries or immediately for work events."""
    def __init__(self, config=None, *, event_driven=False):
        self.validation = ObservationValidation()
        self.config = config if config is not None else {}
        self.builder = None
        self.pending = []
        self.index = 0
        self.closed = False
        self.event_driven = event_driven
        self.update_sequence = 0

    def event_frame(self):
        self.update_sequence += 1
        frame = self.builder.frame(self.index, self.pending)
        frame["update_sequence"] = self.update_sequence
        frame["at_s"] = self.pending[-1]["observed_at_s"]
        self.pending = []
        return frame

    def read(self, stream):
        frames = []
        while not self.closed:
            offset = stream.tell()
            line = stream.readline()
            if not line.endswith(b"\n"):
                stream.seek(offset)
                break
            record = load_json(line.decode("utf-8-sig") if offset == 0 else line)
            index = math.ceil(record["observed_at_s"])
            self.validation.add(record)
            if self.builder is None:
                if record["kind"] != "session_start":
                    raise ValueError("Live capture must start with session_start")
                self.builder = ObservationTokenBuilder(record, self.config)
            if self.event_driven:
                self.pending.append(record)
                self.closed = record["kind"] == "session_end"
                if (self.closed or record["kind"] in
                        {"session_start", "operation", "process", "speech", "gap", "relation"}
                        or record.get("action") in {"speech_transcript", "speech_transcript_corrected",
                                                    "speech_target_confirmed", "spatial_initialized", "part_moved", "part_rotated",
                                                    "head_direction_changed", "head_moved", "part_approached_target",
                                                    "part_left_target", "work_stalled", "work_resumed",
                                                    "attachment_rejected", "attachment_unexpected", "support_generated", "support_approved",
                                                    "support_presented", "unattached_snapshot", "attached_snapshot"}):
                    self.index = index
                    return [self.event_frame()]
                continue
            while self.index < index:
                frames.append(self.builder.frame(self.index, self.pending))
                self.index += 1
                self.pending = []
            self.pending.append(record)
            if record["kind"] == "session_end":
                frames.append(self.builder.frame(self.index, self.pending))
                self.closed = True
        return frames


def follow(log, config, name="C6", *, dialogue_style=None, model_command=None,
           model_source="external-command-unverified", coach=False, worker_id=None, learned_policy=None, solo_simulated=False, solo_auto=False, dynamic_scope=False, event_driven=False, learner_id=None):
    if log.name != "observations.jsonl":
        raise ValueError("Use the current capture's observations.jsonl")
    records = read_observations(log)
    if records[0]["session_id"] != config["session_id"] or records[-1]["kind"] == "session_end":
        raise ValueError("Use the matching active capture")
    if records[0].get("support_condition") in ("none", "baseline"):
        raise ValueError("The no-support and camera baseline conditions cannot run proposed support")
    if learned_policy and learned_policy[0].get("learner_id") not in (None, learner_id):
        raise ValueError("Personal policy belongs to another learner")
    if learned_policy and config["session_id"] in learned_policy[0]["training_sessions"]:
        raise ValueError("Use the learned policy with a capture outside its training sessions")
    if solo_simulated or solo_auto:
        marker = load_json((log.parent / "experiment-mode.json").read_bytes())
        if not coach or marker != {"mode": "solo-auto" if solo_auto else "solo-simulated",
                                  "session_id": config["session_id"]}:
            raise ValueError("Simulated approval is restricted to a matching solo experiment")
    if coach:
        dialogue_style = dialogue_style or "hint"
    if dialogue_style and (config.get("skill_assessment") or {}).get("level") == "novice":
        dialogue_style = "hint"
    folder = log.parent
    profiles = {profile[0]: profile for profile in choose_compositions()}
    if dialogue_style:
        for candidate in profiles:
            if candidate == "C6" or (learned_policy and candidate != name):
                _, fields, selection = profiles[candidate]
                profiles[candidate] = (candidate, fields | DIALOGUE_FIELDS,
                                       {**selection, "dialogue": "include-utterance-and-context-evidence"})
    marker = folder / "support-worker.active"
    worker_id = UUID(worker_id).hex if worker_id else uuid4().hex
    with marker.open("x", encoding="ascii") as owner:
        owner.write(worker_id)
    try:
        follow_session(log, config, profiles, name, worker_id, dialogue_style, model_command, model_source, coach,
                       learned_policy, solo_simulated, solo_auto, dynamic_scope, event_driven, learner_id)
    finally:
        marker.unlink()


def follow_session(log, config, profiles, name, worker_id, dialogue_style, model_command, model_source, coach,
                   learned_policy, solo_simulated=False, solo_auto=False, dynamic_scope=False, event_driven=False, learner_id=None):
    from scene_token_question_projection import QuestionState

    folder = log.parent
    latest_path = folder / "support-latest.json"
    journal = folder / ("support-events-" + worker_id + ".jsonl")
    print(journal, flush=True)
    active = signature = last_sequence = None
    simulated_keys = set()
    simulated_command = None
    waiting_for_reply = None
    sent_reply_ids = set()
    automatic_command = None
    last_automatic_at = -100.0
    pending = pending_key = reviewed = reviewed_key = None
    history = deque(maxlen=12)
    handled = None
    windows = LiveWindows(event_driven=event_driven)
    question_state = QuestionState()
    selected_scope = None
    previous_frame = None
    command_path = folder / "coach-command.json"
    preview_path = folder / "coach-preview.json"
    command_stamp = None
    next_heartbeat = 0.0
    with journal.open("xb") as output, log.open("rb") as stream, ThreadPoolExecutor(max_workers=1) as models:
        while not windows.closed:
            if log.stat().st_size < stream.tell():
                raise ValueError("Capture was truncated")
            frames = windows.read(stream)
            if not frames:
                if not event_driven or previous_frame is None:
                    sleep(.05 if event_driven else .2)
                    continue
                command_changed = False
                if coach:
                    try:
                        stamp = command_path.stat().st_mtime_ns
                    except FileNotFoundError:
                        stamp = None
                    command_changed = stamp is not None and stamp != command_stamp
                    command_stamp = stamp
                if not command_changed and not (pending is not None and pending.done()):
                    if coach and monotonic() >= next_heartbeat:
                        next_heartbeat = monotonic() + 1
                        try:
                            view = load_json(preview_path.read_bytes())
                        except (OSError, ValueError):
                            view = None
                        if view and view.get("worker_id") == worker_id:
                            publish(preview_path, {**view, "created_utc": utc_now()})
                    sleep(.05)
                    continue
            for current in frames:
                for event in current["events"]:
                    projection = question_state.update(event)
                    if projection is not None:
                        append_event(output, {"event_type": "question_projection", **projection})
            frame = frames[-1] if frames else previous_frame
            previous_frame = frame
            at = frame["at_s"]
            index = frame["index"]
            meta = windows.builder.meta
            token = {"schema": TOKEN, "metadata": meta, "tokens": [frame],
                     "delivery": {"contract": "W", "at_s": index, "indices": [index],
                                  "lost": None, "retransmissions": 0}}
            if dynamic_scope:
                try:
                    candidates = load_json((folder / "scene-scope.json").read_bytes())
                except (OSError, ValueError):
                    candidates = {}
                snapshot = frame["snapshot"]
                scopes = [entry for entry in candidates.get("scopes", [])
                          if entry.get("session_id") == meta["session_id"]
                          and snapshot["process_states"].get(entry["task"], {}).get("value") == "started"]
                if len(scopes) > 1:
                    confirmed = context(token).get("part_id")
                    matching = [entry for entry in scopes if entry["part"] == confirmed]
                    if len(matching) == 1:
                        scopes = matching
                if len(scopes) > 1:
                    scopes = [entry for entry in scopes if snapshot["state_end"].get(
                        key("operation", entry["part"], "last_action"), {}).get("value") == "grab"]
                config = validate_config(scopes[0]) if len(scopes) == 1 else None
                scope = (config["task"], config["part"], config["target"]) if config else None
                if scope != selected_scope:
                    waiting_for_reply = automatic_command = reviewed_key = None
                    selected_scope = scope
                if not config:
                    entries = [e for current in frames for e in current["events"]
                               if e["kind"] in {"operation", "process", "speech"}
                               or e.get("action") in {"speech_transcript", "speech_target_confirmed"}]
                    if active is not None and frames:
                        append_event(output, {"event": "after", "session_id": meta["session_id"],
                            "clock_id": meta["clock_id"], "support_id": active, "utc": utc_now(), "token": token,
                            "operations_and_phases": entries, "from_sequence_exclusive": last_sequence})
                    history.extend({**entry, **({"transcript": entry["evidence_note"]}
                        if entry.get("action") == "speech_transcript" else {})} for entry in entries)
                    last_sequence = snapshot["last_sequence"]
                    active = None
                    latest_path.unlink(missing_ok=True)
                    base = {"task": None, "task_label": "作業範囲を確認中", "phase": None,
                            "status": "hold", "reason": "no-unique-verified-task-part-target", "evidence_ids": []}
                    view = coach_snapshot({"token": token}, base, list(history), meta["session_id"],
                                          worker_id, at, last_sequence, handled)
                    view.update(read_only=True, candidates=[], automatic={"active": None}, event_driven=event_driven)
                    publish(folder / "coach-preview.json", view)
                    continue
            skill = config.get("skill_assessment") or {}
            learning_context = context_key(token, config["task"], skill.get("level", "unknown"))
            personal_context = context_key(token, config["task"], skill.get("level", "unknown"),
                                           part=config["part"], personal=True)
            row = evaluate(token, config, profiles[name])
            recommendation = {}
            if learned_policy:
                policy, policy_sha = learned_policy
                recommendation = policy["rules"].get(personal_context if policy.get("learner_id") else learning_context, {})
                candidate = recommendation.get("composition")
                if candidate and candidate != name:
                    alternative = evaluate(token, config, profiles[candidate])
                    if (alternative["decision"] == row["decision"] and alternative["token_bytes"] <= row["token_bytes"]
                            and (not dialogue_style or context(alternative["token"]) == context(row["token"]))):
                        row = alternative
                row["learned_policy"] = {"sha256": policy_sha, "recommendation": recommendation,
                                         "selected_composition": row["composition"]}
            row.update(learning_context=learning_context, skill_assessment=skill or None, learner_id=learner_id,
                       personal_learning_context=personal_context if learner_id else None)
            answer = row["decision"]
            base = answer
            if pending is not None and pending.done():
                reviewed_key, reviewed = pending_key, pending.result()
                pending = None
            if dialogue_style and answer["status"] != "complete":
                dialogue = context(row["token"])
                speech_text = dialogue.get("speech", {}).get("text", "")
                asks_location = any(word in speech_text for word in ("矢印", "具体的な位置", "正確な位置"))
                style = "direct" if solo_auto and asks_location and dialogue.get("part_id") else dialogue_style
                job = model_job(dialogue, answer, config, style)
                if job and at - dialogue["transcript_recorded_at_s"] <= 20:
                    job_key = (dialogue["utterance_id"], dialogue["transcript_revision"], tuple(job["allowed_actions"]),
                               dialogue["part_id"], dialogue["process_id"], dialogue["process_state_at_token"],
                               dialogue["last_observed_operation"], dialogue.get("confirmation", {}).get("reply_id"))
                    if model_command and pending is None and reviewed_key != job_key:
                        pending_key, pending = job_key, models.submit(call_model, job, model_command)
                    if model_command:
                        result = reviewed if reviewed_key == job_key else {
                            "action": "clarify" if job["allowed_actions"] == ["clarify", "hold"] else "hold",
                            "provider_status": "pending"}
                    else:
                        proposed = "hold" if recommendation.get("support_needed") == "no" else recommendation.get("action")
                        result = ({"action": proposed, "provider_status": "learned-policy"}
                                  if coach and proposed in job["allowed_actions"] else
                                  {"action": job["allowed_actions"][0], "provider_status": "rule"})
                    if solo_auto and model_command and result["provider_status"] not in ("pending", "accepted"):
                        result = {"action": job["allowed_actions"][0], "provider_status": "rule-fallback"}
                    answer = apply_action(answer, result)
                    answer["evidence_ids"] = sorted(set(answer["evidence_ids"]) | set(dialogue["evidence_ids"]))
                    source = model_source if model_command and result["provider_status"] != "rule-fallback" else (
                        "learned-policy" if result["provider_status"] == "learned-policy" else "local-rule")
                    row["dialogue"] = {"context": dialogue, "selection": result, "model_source": source}
                    if model_command:
                        row["dialogue"]["model_input"] = job
                    row["decision"] = answer
                else:
                    result = {"action": "hold", "provider_status": "no-current-question"}
                    answer = apply_action(answer, result)
                    row["dialogue"] = {"context": dialogue, "selection": result}
                    row["decision"] = answer
            next_signature = (answer["status"], answer["reason"], answer.get("phase"), answer.get("part"),
                              answer.get("target"), row.get("dialogue", {}).get("context", {}).get("utterance_id"),
                              row.get("dialogue", {}).get("context", {}).get("transcript_revision"),
                              row.get("dialogue", {}).get("selection", {}).get("provider_status"))
            clock = meta["clock_id"]
            session = meta["session_id"]
            if session != config["session_id"]:
                raise ValueError("Capture session changed")
            observations = [e for f in frames for e in f["events"]
                            if e["kind"] in {"operation", "process", "speech"}
                            or e.get("action") in {"speech_transcript", "speech_transcript_corrected", "speech_target_confirmed"}]
            if active is not None and frames:
                append_event(output, {"event": "after", "session_id": session, "clock_id": clock,
                                      "support_id": active, "utc": utc_now(), "token": row["token"],
                                      "operations_and_phases": observations,
                                      "from_sequence_exclusive": last_sequence})
            last_sequence = frame["snapshot"]["last_sequence"]
            if coach:
                history.extend({**{k: e.get(k) for k in ("kind", "action", "object_id", "process_id",
                                                          "process_state", "target_id", "event_id",
                                                          "observed_at_s", "utterance_id", "actor_id")},
                                **({"transcript": e["evidence_note"]}
                                   if e.get("action") in ("speech_transcript", "speech_transcript_corrected") else {})}
                               for e in observations)
                view = coach_snapshot(row, base, list(history), session, worker_id, at, last_sequence, handled)
                view["event_driven"] = event_driven
                if base["status"] == "complete":
                    view["candidates"] = []
                try:
                    command = load_json(command_path.read_bytes())
                except (OSError, ValueError):
                    command = None
                if solo_simulated:
                    question = view["question"].get("utterance_id")
                    candidate = next((item for item in view["candidates"] if item["kind"] == "hint"), None)
                    if candidate is None:
                        candidate = next((item for item in view["candidates"] if item["kind"] == "clarify"), None)
                    if question and candidate:
                        key = (question, candidate["kind"])
                        if key not in simulated_keys:
                            simulated_keys.add(key)
                            simulated_command = approve(view, {**candidate, "session_id": session,
                                                               "revision": view["revision"]})
                            simulated_command["approval_origin"] = "solo-simulated"
                    command = simulated_command
                if solo_auto:
                    view["read_only"] = True
                    view["automatic"] = {"selection": row.get("dialogue", {}).get("selection"),
                                          "active": automatic_command}
                    confirmation = auto_reply(view, waiting_for_reply, config)
                    inbox = folder / "coach-confirmation.json"
                    if confirmation and confirmation["reply_id"] not in sent_reply_ids and not inbox.exists():
                        confirmation["approval_origin"] = "solo-auto-explicit-reply"
                        publish(folder / "coach-preview.json", view)
                        publish(inbox, confirmation)
                        sent_reply_ids.add(confirmation["reply_id"])
                        waiting_for_reply = None
                    current = view["question"]
                    selected = row.get("dialogue", {}).get("selection", {})
                    action = selected.get("action")
                    question = current.get("utterance_id")
                    key = (question, action) if action == "clarify" else (base.get("task"), base.get("part"), action)
                    if (question and action in {"clarify", "hint", "direct"}
                            and selected.get("provider_status") != "pending"
                            and action in {item["kind"] for item in view["candidates"]}
                            and key not in simulated_keys and at - last_automatic_at >= 3):
                        text = {"clarify": "どの部品ですか。部品名を答えてください。",
                                "hint": "取付先の形とコネクタの向きを確認してください。",
                                "direct": "矢印で示された取付先を確認してください。"}[action]
                        automatic_command = approve(view, {"session_id": session, "revision": view["revision"],
                                                           "kind": action, "text": text})
                        automatic_command["approval_origin"] = ("solo-auto-llm" if model_command
                            and selected.get("provider_status") == "accepted" else "solo-auto-rule")
                        simulated_keys.add(key)
                        last_automatic_at = at
                        if action == "clarify" and current.get("speech", {}).get("actor_id"):
                            waiting_for_reply = (question, current["speech"]["actor_id"], at)
                    command = automatic_command
                    view["automatic"]["active"] = command if authorized(command, view) else None
                if not authorized(command, view) or (active is None and command["id"] == handled):
                    active = None
                    latest_path.unlink(missing_ok=True)
                    publish(folder / "coach-preview.json", view)
                    continue
                answer = presentation(command, base)
                if handled != command["id"]:
                    active = handled = command["id"]
                    append_event(output, {"event": "decision", "session_id": session, "clock_id": clock,
                                          "support_id": active, "utc": utc_now(), "purpose": "expert-coaching",
                                          **row, "decision": answer, "expert_command": command,
                                          "expert_observations": view})
                view["handled"] = handled
                publish(folder / "coach-preview.json", view)
            if not coach and next_signature != signature:
                active = uuid4().hex
                signature = next_signature
                append_event(output, {"event": "decision", "session_id": session, "clock_id": clock,
                                      "support_id": active, "utc": utc_now(), "purpose": PURPOSE, **row})
            message = {"schema": SUPPORT_SCHEMA, "worker_id": worker_id, "support_id": active,
                       "session_id": session, "clock_id": clock,
                       "at_s": at, "sequence": frame["snapshot"]["last_sequence"],
                       "created_utc": utc_now(),
                       **{k: v for k, v in answer.items() if k != "evidence_records"}}
            publish(latest_path, message)
            last_sequence = message["sequence"]


def training_examples(events, presentations):
    """Join worker decisions to Unity acknowledgements and order outcomes by Unity time."""
    def token_time(row):
        token = row["token"]
        return token["tokens"][-1].get("at_s", token["delivery"]["at_s"])

    by_id = {}
    for event in events:
        if event.get("event") not in {"decision", "after"}:
            continue
        identity = (event["session_id"], event["clock_id"], event["support_id"])
        if event["event"] == "decision":
            if identity in by_id:
                raise ValueError("Duplicate support decision")
            by_id[identity] = {"decision": event, "followups": [], "presentations": []}
        else:
            by_id[identity]["followups"].append(event)
    for presentation in presentations:
        identity = (presentation["session_id"], presentation["clock_id"], presentation["support_id"])
        if identity in by_id:
            by_id[identity]["presentations"].append(presentation)
    examples = []
    for episode in by_id.values():
        presented = [row for row in episode["presentations"] if row["event_type"] == "presented"]
        first = min(presented, key=lambda row: row["unity_displayed_at_s"], default=None)
        followups = episode["followups"]
        token_before = episode["decision"]["token"]
        if first:
            source_frame = next((row["token"] for row in followups
                                 if token_time(row) == first["token_at_s"]
                                 and row["token"]["tokens"][-1]["snapshot"]["last_sequence"] == first["token_sequence"]), None)
            if source_frame:
                token_before = source_frame
            start = first["unity_displayed_at_s"]
            after_display = [row for row in followups if token_time(row) > start]
            ended = [row["unity_displayed_at_s"] for row in episode["presentations"]
                     if row["event_type"] == "cleared" and row["unity_displayed_at_s"] >= start]
            end = min(ended, default=math.inf)
            operations = [op for row in after_display for op in row["operations_and_phases"]
                          if start < op["observed_at_s"] <= end]
            after = next((row["token"] for row in after_display
                          if token_time(row) >= end), None)
            if after is None and after_display:
                after = after_display[-1]["token"]
        else:
            operations, after = [], None
        examples.append({"schema": SUPPORT_SCHEMA, **episode["decision"], "token": token_before,
                         "presentation": first, "presentation_events": episode["presentations"],
                         "observations_after_presentation": operations, "token_after": after})
    return examples


def read_jsonl(path):
    return [load_json(line) for line in path.read_bytes().splitlines() if line.strip()]


def attach_training_labels(examples, annotations):
    """Attach separately sourced labels to exact capture and support identities."""
    available = {(row["session_id"], row["clock_id"], row["support_id"]) for row in examples}
    labels = {}
    for row in annotations:
        identity = (row["session_id"], row["clock_id"], row["support_id"])
        if identity not in available or identity in labels:
            raise ValueError("Training labels must match unique exported support episodes")
        if not present(row.get("provenance")) or not isinstance(row.get("labels"), dict) or not row["labels"]:
            raise ValueError("Training labels require explicit values and provenance")
        labels[identity] = {"provenance": row["provenance"], "labels": row["labels"]}
    return [{**row, "training_annotation": labels.get((row["session_id"], row["clock_id"], row["support_id"]))}
            for row in examples]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in ("follow", "compare"):
        command = modes.add_parser(mode)
        command.add_argument("log", type=Path)
        command.add_argument("knowledge", type=Path)
    modes.choices["follow"].add_argument("--composition", choices=[p[0] for p in choose_compositions()], default="C6")
    modes.choices["follow"].add_argument("--dialogue", choices=("direct", "hint"))
    modes.choices["follow"].add_argument("--dynamic-scope", action="store_true")
    modes.choices["follow"].add_argument("--solo-auto", action="store_true")
    modes.choices["follow"].add_argument("--solo-simulated", action="store_true")
    modes.choices["follow"].add_argument("--coach", action="store_true",
                                      help="Show candidates on the expert PC; wait for explicit approval")
    modes.choices["follow"].add_argument("--learned-policy", type=Path)
    modes.choices["follow"].add_argument("--learner-id", help="Stable pseudonym for personal policy and training records")
    modes.choices["follow"].add_argument("--event-driven", action="store_true")
    modes.choices["follow"].add_argument("--worker-id", help=argparse.SUPPRESS)
    modes.choices["follow"].add_argument("--model-source", default="external-command-unverified",
                                      help="Recorded provider or mock provenance label")
    modes.choices["follow"].add_argument("--model-command", nargs=argparse.REMAINDER,
                                      help="Opt-in executable receiving limited JSON and returning an action; last option")
    modes.choices["compare"].add_argument("cases", type=Path)
    modes.choices["compare"].add_argument("output", type=Path)
    dataset = modes.add_parser("export")
    for input_name in ("events", "presentations", "output"):
        dataset.add_argument(input_name, type=Path)
    dataset.add_argument("--annotations", type=Path, help="Separate JSONL labels with capture identity and provenance")
    args = parser.parse_args()
    if args.mode == "export":
        examples = training_examples(read_jsonl(args.events), read_jsonl(args.presentations))
        if args.annotations:
            examples = attach_training_labels(examples, read_jsonl(args.annotations))
        with args.output.open("xb") as stream:
            for example in examples:
                append_event(stream, example)
        return
    if getattr(args, "dynamic_scope", False):
        if args.mode != "follow":
            parser.error("Dynamic scope requires a live capture")
        config = {"session_id": read_observations(args.log)[0]["session_id"]}
    else:
        config = validate_config(load_json(args.knowledge.read_bytes()))
    if args.mode == "follow":
        if args.model_command and not (args.dialogue or args.coach):
            parser.error("--model-command requires --dialogue or --coach")
        follow(args.log, config, args.composition, dialogue_style=args.dialogue, model_command=args.model_command,
               model_source=args.model_source, coach=args.coach, worker_id=args.worker_id,
               learned_policy=load_policy(args.learned_policy) if args.learned_policy else None,
               solo_simulated=args.solo_simulated, solo_auto=args.solo_auto, dynamic_scope=args.dynamic_scope,
               event_driven=args.event_driven, learner_id=args.learner_id)
    else:
        labels = load_json(args.cases.read_bytes())
        if not present(labels.get("provenance")):
            parser.error("A source for expected outcomes is required")
        records = read_observations(args.log)
        if config["session_id"] != records[0]["session_id"]:
            parser.error("Knowledge session does not match observations")
        output = {"schema": SUPPORT_SCHEMA, "session_id": config["session_id"],
                  "execution_mode": records[0]["execution_mode"], "annotation_source": labels["provenance"],
                  "rows": compare(records, config, labels["cases"])}
        with args.output.open("xb") as stream:
            stream.write(encode(output))


if __name__ == "__main__":
    main()
