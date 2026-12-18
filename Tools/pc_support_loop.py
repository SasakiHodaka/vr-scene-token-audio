"""PC Scene Token session with loopback default and keyed, explicit LAN mode."""
import argparse
from collections import OrderedDict
from copy import deepcopy
from threading import Condition
import queue
import gzip
import math
from hashlib import sha256
import pc_live_context as context
from pc_scene_token import observation_view
import pc_receiver as pc_receiver
import scene_token_contract_composition as f2_composition
from scene_token_integrated import (canonical_json, from_pc_support, interpret_integrated,
                                    restore_integrated_view, apply_checkpoint_view,
                                    tagged, validate_integrated)
from scene_token_integrated_delta import (apply_integrated_delta, make_integrated_delta,
                                          make_integrated_checkpoint_document)
from scene_token_detail_protocol import (apply_detail_response, fulfill_from_archive,
                                         make_detail_request, wire_bytes)
from pc_voice import Voice
from datetime import datetime
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import secrets
import subprocess
import sys
from pathlib import Path
from threading import Lock, Thread, Event, local
from time import perf_counter
from uuid import uuid4
from urllib.parse import parse_qs, urlsplit

import study_task_information as study
import pc_rework_trial
import pc_guidance
from scene_token_projection_increment import fingerprint
from incremental_observation_packet import IncrementalObservationPacket
from incremental_f2_history import (F2_ORDER_TAIL, IncrementalF2History,
                                    reference_operation_counts)
from scene_token_work_support import publish, utc_now
from unity_observation_pipeline import (Receiver as ObservationReceiver, deliver, encode,
                                       normalize_target_id)

SUPPORT_FAILURE_FRESHNESS_WINDOW_S=10.0


def detail_archive_events(rows, request):
    """Project only the indexed sequence window requested by a detail query."""
    query=request.get("query") or {}
    selected=rows
    lower=query.get("after_sequence")
    upper=query.get("at_or_before_sequence")
    # Captured session rows have contiguous one-based sequence numbers. Use that
    # invariant to avoid copying the complete archive for a bounded detail read.
    if (type(lower) is int and lower>=0 and type(upper) is int and upper>=lower
            and upper<=len(rows)):
        selected=rows[lower:upper]
    events=[]
    for row in selected:
        event_type=row.get("action") or row.get("kind")
        if query.get("event_type") is not None and query["event_type"] not in (event_type,row.get("kind")):
            continue
        if query.get("part_id") is not None and query["part_id"]!=row.get("object_id"):
            continue
        if query.get("target_id") is not None and query["target_id"]!=row.get("target_id"):
            continue
        event={key:value for key,value in {
            "event_id":row.get("event_id"),"event_type":event_type,"kind":row.get("kind"),
            "part_id":row.get("object_id"),"target_id":normalize_target_id(row.get("target_id")),
            "action":row.get("action"),"time_s":row.get("observed_at_s"),
            "sequence":row.get("sequence"),"reason":row.get("reason"),
            "position":row.get("position"),"rotation":row.get("rotation")}.items()
            if value is not None}
        events.append(event)
    return events


class CaptureIndex:
    """Canonical JSON list digest and live forecast, reconstructed on archive replay."""
    def __init__(self, assembly_definition=None):
        self.digest = sha256(b"[")
        self.ids = set()
        self.forecast = context.LiveForecast(assembly_definition)

    def append(self, rows):
        suffix = rows[len(self.ids):]
        unseen = set()
        digest = self.digest.copy()
        for row in suffix:
            key = row["event_id"]
            if key in self.ids or key in unseen:
                raise ValueError("Invalid capture")
            if self.ids or unseen:
                digest.update(b",")
            digest.update(encode(row))
            unseen.add(key)
        self.ids.update(unseen)
        self.digest = digest
        final = digest.copy()
        final.update(b"]")
        return final.hexdigest(), self.forecast.append(suffix)


def capture(rows, timing=None, packet=None, f2_state=None, index=None):
    capture_started = perf_counter()
    first, last = rows[0], rows[-1]
    keys = ("session_id", "clock_id", "coordinate_frame")
    if first["kind"] != "session_start" or (index is None and len({r["event_id"] for r in rows}) != len(rows)):
        raise ValueError("Invalid capture")
    if any(not isinstance(r["observed_at_s"], (int, float)) or isinstance(r["observed_at_s"], bool)
           or not math.isfinite(r["observed_at_s"])
           or r["sequence"] != i+1 or any(r[k] != first[k] for k in keys)
           or (i and r["observed_at_s"] < rows[i-1]["observed_at_s"]) for i in range(len(index.ids) if index else 0, len(rows)) for r in (rows[i],)):
        raise ValueError("Inconsistent observation stream")
    if packet is None:
        packet = study.produce(rows, {})
    frame = study.export_frame(packet, packet["tokens"][-1])
    state = study.project(rows, packet, "state")
    event = {k:last[k] for k in ("kind","action","object_id","target_id","event_id","actor_id",
                                 "source","utterance_id","audio_sha256","audio_duration_s",
                                 "audio_capture_interval",
                                 "speech_based_on_version","state_version_at_commit",
                                 "recognition_confidence","recognition_started_utc",
                                 "recognition_completed_utc","recognition_elapsed_ms") if k in last}
    if last.get("action") == "speech_transcript" and last.get("evidence_note"):
        event["recognized_text"] = last["evidence_note"]
        if "target_id" in event:
            event["target_id"] = normalize_target_id(event["target_id"])
    # A pause is a measured interval, not evidence that the learner is confused.
    previous = rows[-2] if len(rows)>1 else first
    interval = last["observed_at_s"] - previous["observed_at_s"]
    state_ready = perf_counter()
    composition_started = perf_counter()
    if f2_state is None:
        # Reference path retained for standalone callers and parity checks.
        last_index = len(packet["tokens"]) - 1
        observed = ObservationReceiver(encode(deliver(packet, "F", last_index)))
        target_order = {}
        for subject in dict.fromkeys(r.get("object_id") for r in rows
                                     if r["kind"] == "operation" and r.get("object_id")):
            request = {"purpose": "operations", "subject": subject,
                       "precision": "target-order", "proof": "root"}
            composition = f2_composition.compose(observed, [request])
            fragment_id = composition["judgments"][0]
            if fragment_id:
                subject_events = [r for r in rows if r["kind"] == "operation"
                                  and r.get("object_id") == subject][-F2_ORDER_TAIL:]
                targets = [normalize_target_id(row.get("target_id")) for row in subject_events]
                if targets and any(target is not None for target in targets):
                    target_order[subject] = {
                        "targets": targets,
                        "evidence_ids": sorted(row["event_id"] for row in subject_events),
                        "range": [subject_events[0]["sequence"], subject_events[-1]["sequence"]]}
        history_complete = all(row.get("known") is True and row["kind"] != "gap" for row in rows)
        if not history_complete:
            target_order = {}
        held_parts = {}
        latest_rejection = None
        rejection_events = []
        for row in rows:
            if row.get("known") is not True or row["kind"] == "gap":
                held_parts.clear()
                continue
            part = row.get("object_id")
            action = row.get("action")
            if row["kind"] == "operation" and part:
                if action == "grab":
                    held_parts[part] = row["event_id"]
                elif action in ("release", "attach", "detach"):
                    held_parts.pop(part, None)
                    if action == "attach" and latest_rejection and latest_rejection["part"] == part:
                        latest_rejection = None
            if action == "attachment_rejected" and part:
                latest_rejection = {"part": part, "target_id": normalize_target_id(row.get("target_id")),
                                    "event_id": row["event_id"], "at_s": row["observed_at_s"]}
                rejection_events.append(latest_rejection)
        now = rows[-1]["observed_at_s"]
        recent_rejections = [event for event in rejection_events
                             if 0 <= now - event["at_s"] <= 5.0
                             and not any(r["kind"] == "operation" and r.get("action") == "attach"
                                         and r.get("object_id") == event["part"]
                                         and r["observed_at_s"] >= event["at_s"] for r in rows)]
        latest_rejection = recent_rejections[-1] if recent_rejections else None
        speech_context = {"held_parts": held_parts, "latest_rejection": latest_rejection,
                          "recent_rejections": recent_rejections}
        operations = [row for row in rows if row.get("known") is True and row["kind"] == "operation"
                      and row.get("object_id") and 0 <= now - row["observed_at_s"] <= 5.0]
        latest_operation = max(operations, key=lambda row: row["observed_at_s"]) if operations else None
        current = (latest_operation if latest_operation
                   and latest_operation.get("action") in ("grab", "move", "rotate", "attach") else None)
        failure_parts = {item["part"] for item in recent_rejections}
        failure = max(recent_rejections, key=lambda item: item["at_s"]) if len(failure_parts) == 1 else None
        speech_summary = {"schema": "scene-token-speech-summary/1",
                          "current_target": ({"part": current["object_id"], "event_id": current["event_id"],
                                              "at_s": current["observed_at_s"]} if current else None),
                          "held_parts": [{"part": part, "event_id": event_id}
                                         for part, event_id in held_parts.items()],
                          "recent_rejections": ([failure] if failure else []),
                          "failure_ambiguous": len(failure_parts) > 1}
        f2 = {"schema": "scene-token-f2-operations/2",
              "version": composition["version"] if target_order else None,
              "target_order": target_order,
              "target_order_scope": f"per_part_tail/{F2_ORDER_TAIL}",
              "operation_counts": reference_operation_counts(rows),
              "speech_context": speech_context,
              "speech_summary": speech_summary}
    else:
        f2 = f2_state
    f2_ready = perf_counter()
    tracking_rows = rows
    if f2_state is not None:
        cutoff = last["observed_at_s"] - .5
        start = len(rows) - 1
        while start > 0 and rows[start - 1]["observed_at_s"] >= cutoff:
            start -= 1
        tracking_rows = rows[start:]
    version, forecast = index.append(rows) if index else (fingerprint(rows), context.prediction(rows))
    token = dict(schema="pc-support/1", f2=f2, **{k:first[k] for k in keys}, sequence=len(rows),
                version=version, at_s=last["observed_at_s"], event=event,
                interval=interval, previous=previous["event_id"], scene=study.replay.project(frame),
                valid=f2["operation_counts"] is not None,
                tracking=context.tracking(tracking_rows), forecast=forecast,
                attachments=state["attachment"], rotation=state["rotation"], speech=state["speech"])
    if timing is not None:
        timing.update(token_projection_ms=timing.get("incremental_packet_update_ms",0)
                      +1000*(state_ready-capture_started),
                      f2_composition_ms=timing.get("incremental_f2_update_ms",
                                                   1000*(f2_ready-composition_started)),
                      capture_total_ms=1000*(perf_counter()-capture_started))
    return token


def integrated_transport_route(previous, current):
    """Choose the wire operation, promoting any crossed checkpoint boundary."""
    if previous is None or previous["identity"]["session_id"] != current["identity"]["session_id"]:
        return "integrated-token"
    if current["identity"]["sequence"] // 256 > previous["identity"]["sequence"] // 256:
        return "integrated-checkpoint"
    return "integrated-delta"


def _rank_observed_failures(rows, current_event_id, now_s):
    """Order observed rejection evidence without presenting recency as work impact."""
    ranked=[]
    for row in rows:
        at_s=row.get("at_s")
        age_s=(round(max(0.0,now_s-at_s),3) if type(now_s) in (int,float)
               and type(at_s) in (int,float) else None)
        current=row.get("event_id")==current_event_id
        row=dict(row,priority=("current_trigger" if current else "coexisting"),
                 priority_reason=("triggering_observation" if current else "observed_recency"),
                 freshness=("fresh" if age_s is not None and age_s<=SUPPORT_FAILURE_FRESHNESS_WINDOW_S else
                            "aging" if age_s is not None else "unknown"),
                 age_s=age_s)
        ranked.append(row)
    ranked.sort(key=lambda row:(row["event_id"]!=current_event_id,
                                row["age_s"] if row["age_s"] is not None else float("inf"),
                                row["event_id"]))
    for index,row in enumerate(ranked):
        row["priority_rank"]=index+1
    return ranked


def _prioritize_failures_by_workflow(token, rows, current_event_id, definition):
    """Use only matching derived DAG state to distinguish workflow impact from event recency."""
    progress = token.get("assembly_progress")
    expected_ref = ({"definition_id":definition.definition_id,"version":definition.version}
                    if definition and definition.definition_id and definition.version else None)
    linked = (isinstance(progress, dict) and progress.get("status") == "available"
              and expected_ref is not None
              and token.get("assembly_definition_ref") == expected_ref
              and progress.get("definition_id") == expected_ref["definition_id"]
              and progress.get("definition_version") == expected_ref["version"])
    steps_by_part = {}
    if linked:
        for step in definition.steps:
            steps_by_part.setdefault(step.part, step)
    ranked = []
    impact_rank = {"prerequisite_blocked":0,"misattached":1,"active_phase":2,
                   "ready_phase":3,"other_declared_phase":4,
                   "not_in_current_workflow":5,"unknown":6}
    for source in rows:
        row = dict(source)
        impact, phase, prerequisites = "unknown", None, []
        if linked:
            step = steps_by_part.get(row.get("part"))
            if step is None:
                impact = "not_in_current_workflow"
            else:
                phase = step.phase
                blocked = next((item for item in progress.get("blocked_steps", [])
                               if item.get("phase") == phase), None)
                misattached = any(item.get("phase") == phase
                                  for item in progress.get("misattached_steps", []))
                ready = any(item.get("phase") == phase for item in progress.get("ready_steps", []))
                if blocked and blocked.get("missing_prerequisites"):
                    impact, prerequisites = "prerequisite_blocked", list(blocked["missing_prerequisites"])
                elif misattached:
                    impact = "misattached"
                elif progress.get("active_phase") == phase:
                    impact = "active_phase"
                elif ready:
                    impact = "ready_phase"
                else:
                    impact = "other_declared_phase"
        row["work_impact"] = impact
        row["phase"] = phase
        row["missing_prerequisite_ids"] = prerequisites
        row["priority_reason"] = ("workflow_prerequisite_gap" if impact == "prerequisite_blocked"
                                  else "workflow_misattachment" if impact == "misattached"
                                  else "active_work_phase" if impact == "active_phase"
                                  else "current_trigger" if row.get("event_id") == current_event_id
                                  else "workflow_phase_context" if impact not in
                                  ("unknown", "not_in_current_workflow") else "observed_recency")
        row["priority"] = "current_trigger" if row.get("event_id") == current_event_id else "coexisting"
        ranked.append(row)
    ranked.sort(key=lambda row:(impact_rank[row["work_impact"]],
                                row["event_id"] != current_event_id,
                                row.get("age_s") if type(row.get("age_s")) in (int,float) else float("inf"),
                                row.get("event_id") or ""))
    for index, row in enumerate(ranked):
        row["priority_rank"] = index + 1
    return ranked


def facts(token):
    token = observation_view(token)
    event = token["event"]
    if not token["valid"] or event["kind"] == "session_end":
        return None
    if event.get("action")=="speech_transcript" and event.get("actor_id", "learner")=="learner":
        return context.question(token)
    if event.get("action") == "attachment_rejected":
        recent = token.get("f2", {}).get("speech_context", {}).get("recent_rejections", [])
        failures = [dict(part=row.get("part"), target_id=normalize_target_id(row.get("target_id")),
                         event_id=row.get("event_id"), at_s=row.get("at_s"),
                         status="observed")
                    for row in recent if isinstance(row, dict) and row.get("event_id")]
        if not any(row["event_id"] == event["event_id"] for row in failures):
            failures.append(dict(part=event.get("object_id"), target_id=normalize_target_id(event.get("target_id")),
                                 event_id=event["event_id"], at_s=token["at_s"], status="observed"))
        failures=_rank_observed_failures(failures,event["event_id"],token.get("at_s"))
        return dict(kind="rejected", part=event.get("object_id"), target_id=normalize_target_id(event.get("target_id")),
                    evidence=[event["event_id"]], coexisting_failures=failures,
                    current_at_s=token.get("at_s"))
    # Do not lose a rejection followed by pose samples in the same read.
    for _,eid,action,part in reversed(token.get("changes",[])):
        if action=="attachment_rejected":
            recent = token.get("f2", {}).get("speech_context", {}).get("recent_rejections", [])
            failures = [dict(part=row.get("part"), target_id=normalize_target_id(row.get("target_id")),
                             event_id=row.get("event_id"), at_s=row.get("at_s"),
                             status="observed")
                        for row in recent if isinstance(row, dict) and row.get("event_id")]
            failures=_rank_observed_failures(failures,eid,token.get("at_s"))
            return dict(kind="rejected",part=part,evidence=[eid],
                        coexisting_failures=failures,current_at_s=token.get("at_s"))
        if action in ("grab","release","attach","detach","process","gap"):
            break
    if token["interval"] >= 10:
        return dict(kind="interval", seconds=token["interval"],
                    evidence=[token["previous"],event["event_id"]])
    return None


def qwen(fact, cancel_event=None):
    import local_agent_team as team
    models = team.doctor(cancel_event=cancel_event)
    result = team.ask(team.REVIEWER,
        "Select the matching assistance from observed events and the provided domain requirements. "
        "For attachment_rejected, choose check_socket only when workflow_requirements.status is ready. "
        "If required tools or prerequisites are unknown, unavailable, blocked, or the definition mismatches, "
        "choose abstain; the system will provide a grounded hold instruction. An interval means only "
        "that time passed, choose offer_help. Never turn unknown tool state into an unavailable claim.",
        dict(event="attachment_rejected" if fact["kind"]=="rejected" else fact["kind"],
             evidence=fact["evidence"], part=fact.get("part"), target=fact.get("target_id"),
             work_constraints={k:v for k,v in fact.get("guidance", {}).items() if k != "text"},
             workflow_requirements=fact.get("workflow_requirements")),
        {"choice":{"type":"string","enum":["check_socket","offer_help","abstain"]}},
        models, fresh=True, cancel_event=cancel_event)
    return result["answer"]["choice"]


TEXT = {"check_socket":"取付先を一緒に確認しましょう。", "offer_help":"手助けが必要ですか？"}


class IntegratedReceiverProcess:
    """Persistent independent JSONL process; its only input is the integrated token."""
    def __init__(self):
        script = Path(__file__).with_name("scene_token_integrated_receiver.py")
        self.process = subprocess.Popen([sys.executable, "-B", str(script)], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        self.responses = queue.Queue()
        self.lock = Lock()
        self.reader = Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        try:
            for line in self.process.stdout:
                self.responses.put(line)
        finally:
            self.responses.put(None)

    def request(self, token, timeout=5):
        payload = (canonical_json(token) + "\n").encode("utf-8")
        with self.lock:
            if self.process.poll() is not None:
                raise RuntimeError("integrated receiver process exited")
            self.process.stdin.write(payload)
            self.process.stdin.flush()
            line = self.responses.get(timeout=timeout)
            if line is None:
                raise RuntimeError("integrated receiver closed its output")
            result = json.loads(line.decode("utf-8"))
            if result.get("error"):
                raise ValueError(result["error"])
            return result

    def close(self):
        if self.process.stdin and not self.process.stdin.closed:
            try:
                self.process.stdin.close()
            except OSError:
                pass
        if self.process.poll() is None:
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.terminate()
                self.process.wait(timeout=3)
        if self.process.stdout and not self.process.stdout.closed:
            self.process.stdout.close()


class Session:
    def _support_context_age_s(self):
        if self.observation_received_at is None:
            return float("inf")
        return max(0.0, perf_counter() - self.observation_received_at)

    def _support_context_stale(self):
        return self.fact is not None and self._support_context_age_s() > SUPPORT_FAILURE_FRESHNESS_WINDOW_S

    def _current_situation_assessment(self):
        assessment = self.assess_situation(self.fact)
        elapsed = self._support_context_age_s()
        rows = assessment.get("observed", {}).get("coexisting_failures", [])
        for row in rows:
            base_age = row.get("age_s")
            age_s = base_age + elapsed if type(base_age) in (int, float) and math.isfinite(base_age) else None
            row["age_s"] = round(age_s, 3) if age_s is not None else None
            row["freshness"] = ("fresh" if age_s is not None and age_s <= SUPPORT_FAILURE_FRESHNESS_WINDOW_S
                                else "aging" if age_s is not None else "unknown")
        selected_id = assessment.get("observed", {}).get("selected_issue_event_id")
        selected = next((row for row in rows if row.get("event_id") == selected_id), None)
        if selected_id and (selected is None or selected.get("freshness") != "fresh"):
            assessment["inference"]["assistance_need"] = "expert_issue_refresh_required"
            if "fresh_observation" not in assessment["inference"]["missing_information"]:
                assessment["inference"]["missing_information"].append("fresh_observation")
        return assessment

    def __init__(self, folder, infer=qwen, unity=None, f2_order_tail=F2_ORDER_TAIL, resume=False,
                 assembly_definition=None):
        if folder.exists() and not resume:
            if (not folder.is_dir()
                    or any(path.name != "assembly-definition.json" for path in folder.iterdir())):
                raise FileExistsError(f"Session folder already contains data: {folder}")
        folder.mkdir(parents=True, exist_ok=True)
        self.folder, self.infer, self.unity = folder, infer, unity
        self.lock, self.source_lock, self.log_lock = Lock(), Lock(), Lock()
        self.request_options = local()
        self.cv=Condition(self.lock)
        self.rev=0
        self.recent=[]
        self.caption=None
        self.voice=Voice(self)
        self.access_key=None
        self.remote_host=None
        self.advertise_host=None
        self.allowed_hosts=set()
        archive_path = folder / "observations.jsonl"
        restored_rows = []
        if resume:
            if not archive_path.exists():
                raise FileNotFoundError(f"Cannot resume without {archive_path}")
            restored_rows = [json.loads(line) for line in archive_path.read_text(encoding="utf-8").splitlines() if line]
            if not restored_rows:
                raise ValueError("Cannot resume an empty observation archive")
        session_id = restored_rows[0]["session_id"] if restored_rows else uuid4().hex
        definition_path = folder / "assembly-definition.json"
        if definition_path.is_file():
            stored_definition = pc_guidance.assembly_definition_from_dict(
                json.loads(definition_path.read_text(encoding="utf-8")))
            if assembly_definition is not None and assembly_definition != stored_definition:
                raise ValueError("Session assembly definition differs from its persisted ID/version contract")
            assembly_definition = stored_definition
        elif assembly_definition is not None:
            if resume:
                raise FileNotFoundError("Cannot resume a versioned assembly Session without assembly-definition.json")
            if not assembly_definition.definition_id or not assembly_definition.version:
                raise ValueError("Persisted Session assembly definition requires an ID and version")
            definition_bytes = json.dumps(
                pc_guidance.assembly_definition_to_dict(assembly_definition),
                ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False).encode("utf-8") + b"\n"
            temp_definition = definition_path.with_suffix(".json.tmp")
            temp_definition.write_bytes(definition_bytes)
            os.replace(temp_definition, definition_path)
        if assembly_definition is not None and not isinstance(assembly_definition, pc_guidance.AssemblyDefinition):
            raise TypeError("assembly_definition must be a validated AssemblyDefinition")
        self.workflow_definition = assembly_definition or pc_guidance.drone_assembly_workflow()
        self.trial = study.Trial(session_id, definition=self.workflow_definition)
        if restored_rows:
            self._restore_trial(restored_rows)
        self.version = self.token = self.fact = self.candidate = self.hint = self.detail = None
        self.integrated_token = self.integrated_view = None
        self.integrated_wire_token = None
        self.integrated_interpretation = None
        self.integrated_rule_candidate = None
        self.expert_view_history = OrderedDict()
        self.voice_versions = OrderedDict()
        self.support_record = None
        self.support_history = []
        self.input_basis = "pc-support/1"
        # Only explicitly supplied versioned geometry is trusted for numeric pose guidance.
        self.assembly_definition = assembly_definition
        self.integrated_receiver = None
        self.capture_index = CaptureIndex(self.workflow_definition)
        # Keep the full event archive and incremental F2 history, but bound the
        # expensive per-second observation-frame cache used for the latest view.
        self.incremental_projection = IncrementalObservationPacket(history_limit=256)
        self.incremental_f2 = IncrementalF2History(f2_order_tail)
        self.resume_rows = []
        self.resume_checkpoint_status = "fresh"
        if restored_rows:
            self.resume_rows = deepcopy(restored_rows)
        self.send_lock = Lock()
        self.ai = "idle"
        self.started = {}
        self.source = None
        self.rows = []
        self.unity_rows = []
        self.pending = Event()
        self.inference_cancel = None
        self.inference_generation = 0
        self.observation_received_at = perf_counter()
        self.closed = False
        self.changes_lost=0
        if restored_rows:
            self._restore_projection(restored_rows, f2_order_tail)
            self._restore_live_state(restored_rows)
            self._restore_support_history()
            if self.infer is not None and self.fact is not None and self.hint is None:
                self.ai = "pending"
                self.pending.set()
        self.worker = Thread(target=self.analyze, daemon=True)
        self.worker.start()

    def _restore_trial(self, rows):
        self.trial.restore(rows)

    def _restore_projection(self, rows, tail_limit):
        packet = self.incremental_projection.append(rows)
        archive_chain = bytes(32)
        for row in rows:
            archive_chain = sha256(archive_chain + row["event_id"].encode("utf-8") + b"\0").digest()
        checkpoint_path = self.folder / "f2-checkpoint.json"
        restored = None
        if checkpoint_path.exists():
            try:
                document = json.loads(checkpoint_path.read_text(encoding="utf-8"))
                if (not isinstance(document, dict)
                        or set(document) != {"schema", "f2_state", "sha256"}
                        or document.get("schema") != "pc-support-session-checkpoint/1"):
                    raise ValueError("unsupported persisted session checkpoint")
                checkpoint = document["f2_state"]
                checkpoint_bytes = json.dumps(checkpoint, ensure_ascii=False, sort_keys=True,
                                              separators=(",", ":"), allow_nan=False).encode("utf-8")
                if sha256(checkpoint_bytes).hexdigest() != document["sha256"]:
                    raise ValueError("persisted F2 checkpoint digest mismatch")
                candidate = IncrementalF2History.from_checkpoint(checkpoint)
                identity = [rows[0][key] for key in ("session_id", "clock_id", "coordinate_frame")]
                if (candidate.sequence != rows[-1]["sequence"]
                        or list(candidate.identity or ()) != identity
                        or candidate.event_chain != archive_chain):
                    raise ValueError("F2 checkpoint does not match the observation archive")
                if tail_limit != F2_ORDER_TAIL and candidate.tail_limit != tail_limit:
                    raise ValueError("configured F2 tail limit differs from the saved session")
                restored = candidate
                self.resume_checkpoint_status = "checkpoint_restored"
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
                self.resume_checkpoint_status = "archive_replay_checkpoint_rejected"
        if restored is None:
            restored = IncrementalF2History(tail_limit)
            f2_state = restored.append(rows, packet)
        else:
            f2_state = restored.append([], packet)
        self.incremental_f2 = restored
        source = capture(rows, packet=packet, f2_state=f2_state, index=self.capture_index)
        self._stamp_assembly_reference(source)
        source["changes"] = []
        self.rows = deepcopy(rows)
        self.source = source
        self.token = source
        self.version = source["version"]
        self.fact = self._ground(source, facts(source))
        self.input_basis = "pc-support/1"
        tracked = [[row["sequence"], row["event_id"], row.get("action", row["kind"]), row.get("object_id")]
                   for row in rows if row["kind"] in ("operation", "process", "gap", "speech")
                   or row.get("action") in ("attachment_rejected", "speech_transcript")]
        self.recent = tracked[-512:]
        self.changes_lost = tracked[-513][0] if len(tracked) > 512 else 0
        if rows[0].get("clock_id", "").endswith("/unity-monotonic"):
            for item in rows:
                if not item.get("server_asr_marker"):
                    self.unity_rows.append(dict(item, sequence=len(self.unity_rows)+1))

    def _restore_live_state(self, rows):
        events_path = self.folder / "events.jsonl"
        if not events_path.exists():
            return
        logs = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line]
        received = {row.get("token", {}).get("version"):row
                    for row in logs if row.get("kind") == "received"}
        decisions = [row for row in logs if row.get("kind") == "decision"]
        decision = next((row for row in reversed(decisions)
                         if row.get("action") in ("approve", "edit", "direct")
                         and isinstance(row.get("hint"), dict)), None)
        if decision is None:
            return
        hint = decision["hint"]
        prior = received.get(decision.get("version"), {})
        prior_token = prior.get("token", {})
        prior_fact = prior.get("fact") or {}
        approved_sequence = prior_token.get("sequence", rows[-1]["sequence"])
        part = prior_fact.get("part")
        related = prior_fact.get("related_failure")
        if not part and isinstance(related, dict):
            part = related.get("part")
        self.hint = deepcopy(hint) if decision.get("version") == self.version else None
        self.support_record = dict(support_id=hint["id"], target_part=part, text=hint["text"],
                                   evidence_ids=list(hint.get("evidence", [])),
                                   decision=decision.get("action"), approved_sequence=approved_sequence,
                                   situation=self._support_situation(prior_fact),
                                   support_plan=hint.get("support_plan"),
                                   approved_at=decision.get("time"), result="pending_observation")
        completion = next((row for row in reversed(rows) if row.get("sequence", 0) > approved_sequence
                           and row.get("kind") == "operation" and row.get("action") == "attach"
                           and row.get("object_id") == part), None)
        if completion:
            self.support_record.update(result="attached_after_approval",
                                       result_event_id=completion["event_id"],
                                       result_sequence=completion["sequence"],
                                       result_observed_at_s=completion["observed_at_s"],
                                       causal_effect="not_established")
        self.ai = "decided" if self.hint else "idle"

    def _restore_support_history(self):
        """Load only completed support/outcome pairs; never infer causality from sequence."""
        events_path = self.folder / "events.jsonl"
        if not events_path.exists():
            return
        # Stream the append-only event archive and cap retention as we go; never
        # materialize the full log or all historical cases during Session resume.
        with events_path.open("r",encoding="utf-8") as stream:
            for line in stream:
                if not line:
                    continue
                try:
                    row=json.loads(line)
                except json.JSONDecodeError:
                    continue
                case=row.get("support_case") if row.get("kind")=="clear" else None
                if isinstance(case,dict) and case.get("support_id") and case.get("text"):
                    self.support_history.append(case)
                    if len(self.support_history)>100:
                        del self.support_history[:-100]

    def _ground(self, token, fact):
        self._stamp_assembly_reference(token)
        if not fact:
            return fact
        step, _ = pc_guidance.active_step(token, self.workflow_definition)
        result = dict(fact)
        if fact.get("kind") == "rejected" and fact.get("coexisting_failures"):
            result["coexisting_failures"] = _prioritize_failures_by_workflow(
                token, fact["coexisting_failures"],
                next(iter(fact.get("evidence", [])), None), self.workflow_definition)
            rows = result["coexisting_failures"]
            linked = any(row.get("work_impact") not in
                         ("unknown", "not_in_current_workflow") for row in rows)
            current_ids = set(fact.get("evidence", []))
            result["priority_selection_required"] = bool(
                linked and rows and rows[0].get("event_id") not in current_ids)
            current_at_s = token.get("at_s")
            result["current_at_s"] = current_at_s
            for row in rows:
                event_at_s = row.get("at_s")
                age_s = (current_at_s - event_at_s
                         if type(current_at_s) in (int, float) and math.isfinite(current_at_s)
                         and type(event_at_s) in (int, float) and math.isfinite(event_at_s)
                         else None)
                row["age_s"] = round(age_s, 3) if age_s is not None and age_s >= 0 else None
                row["freshness"] = ("fresh" if row["age_s"] is not None
                                    and row["age_s"] <= SUPPORT_FAILURE_FRESHNESS_WINDOW_S
                                    else "aging" if row["age_s"] is not None else "unknown")
        if not step and fact.get("kind") == "rejected" and self.assembly_definition:
            matching_steps = [candidate for candidate in self.assembly_definition.steps
                              if candidate.part == fact.get("part")]
            if len(matching_steps) == 1:
                step = matching_steps[0]
                result["active_phase_observed"] = False
        if step and fact.get("kind") == "rejected":
            result["phase"] = step.phase
            requirements = self._workflow_requirements(token, step)
            if requirements:
                if (result.get("active_phase_observed") is False
                        and requirements.get("status") != "definition_mismatch"):
                    requirements["status"] = "active_phase_unavailable"
                result["workflow_requirements"] = requirements
        guidance = pc_guidance.diagnose(
            token, fact, self.assembly_definition,
            workflow=self.workflow_definition if self.assembly_definition else None)
        if guidance:
            result["guidance"] = guidance
        return result

    def _workflow_requirements(self, token, step):
        """Join versioned definition requirements with fresh, evidence-linked tool state."""
        definition = self.assembly_definition
        if not definition or not step:
            return None
        expected_ref = {"definition_id":definition.definition_id,
                        "version":definition.version}
        definition_evidence = f"assembly-definition:{definition.definition_id}@{definition.version}"
        base = {"schema":"scene-token-work-requirements/1", "phase":step.phase,
                "part":step.part, "mount":step.mount,
                "prerequisite_ids":list(step.prerequisites),
                "required_tool_ids":list(step.required_tools),
                "definition_ref":expected_ref, "definition_evidence_id":definition_evidence,
                "is_observed_fact":False}
        if token.get("assembly_definition_ref") != expected_ref:
            return {**base, "status":"definition_mismatch",
                    "missing_prerequisite_ids":[],
                    "tool_readiness":{"status":"unknown", "unknown_tool_ids":list(step.required_tools),
                                       "unavailable_tool_ids":[], "evidence_ids":[]}}
        # Recompute from the current facts and evidence instead of trusting a
        # cached projection that may belong to an older tool observation.
        progress = pc_guidance.assembly_progress(token, definition)
        if progress.get("status") != "available":
            return {**base, "status":"workflow_state_unavailable",
                    "missing_prerequisite_ids":[],
                    "tool_readiness":{"status":"unknown", "unknown_tool_ids":list(step.required_tools),
                                       "unavailable_tool_ids":[], "evidence_ids":[]}}
        prerequisite_row = next((row for row in progress.get("blocked_steps", [])
                                 if row.get("phase") == step.phase), {})
        missing_prerequisites = list(prerequisite_row.get("missing_prerequisites", []))
        tool_block = next((row for row in progress.get("tool_blocked_steps", [])
                           if row.get("phase") == step.phase), None)
        ready = next((row for row in progress.get("ready_steps", [])
                      if row.get("phase") == step.phase), None)
        if missing_prerequisites:
            status, readiness = "prerequisites_blocked", "not_assessed_until_phase_ready"
            unknown, unavailable, evidence = [], [], []
        elif tool_block:
            unknown = list(tool_block.get("unknown_tools", []))
            unavailable = list(tool_block.get("missing_tools", []))
            evidence = list(tool_block.get("evidence_ids", []))
            readiness = "unknown" if unknown else "unavailable"
            status = "tool_state_unknown" if unknown else "tool_unavailable"
        elif ready:
            status = "ready"
            evidence = list(ready.get("tool_evidence_ids", []))
            readiness = "ready" if step.required_tools else "not_required"
            unknown, unavailable = [], []
        else:
            status, readiness = "workflow_state_unavailable", "unknown"
            unknown, unavailable, evidence = list(step.required_tools), [], []
        return {**base, "status":status,
                "missing_prerequisite_ids":missing_prerequisites,
                "tool_readiness":{"status":readiness,
                                   "unknown_tool_ids":unknown,
                                   "unavailable_tool_ids":unavailable,
                                   "evidence_ids":evidence}}

    @staticmethod
    def _workflow_hold_text(requirements):
        if requirements.get("status") == "definition_mismatch":
            return "\u4f5c\u696d\u5b9a\u7fa9\u306eID\u307e\u305f\u306fversion\u304c\u4e00\u81f4\u3057\u307e\u305b\u3093\u3002\u6307\u5c0e\u8005\u304c\u4f5c\u696d\u5b9a\u7fa9\u3092\u78ba\u8a8d\u3059\u308b\u307e\u3067\u4f5c\u696d\u3092\u4fdd\u7559\u3057\u3066\u304f\u3060\u3055\u3044\u3002"
        missing_steps = requirements.get("missing_prerequisite_ids", [])
        if missing_steps:
            return ("\u524d\u63d0\u5de5\u7a0b\u300c" + "\u3001".join(missing_steps)
                    + "\u300d\u306e\u6210\u7acb\u3092\u78ba\u8a8d\u3067\u304d\u3066\u3044\u307e\u305b\u3093\u3002\u73fe\u72b6\u3092\u78ba\u8a8d\u3059\u308b\u307e\u3067\u4f5c\u696d\u3092\u4fdd\u7559\u3057\u3066\u304f\u3060\u3055\u3044\u3002")
        readiness = requirements.get("tool_readiness", {})
        unknown = readiness.get("unknown_tool_ids", [])
        if unknown:
            return ("\u5fc5\u8981\u5de5\u5177\u300c" + "\u3001".join(unknown)
                    + "\u300d\u306e\u72b6\u614b\u306f\u672a\u89b3\u6e2c\u3067\u3059\u3002\u5de5\u5177\u306e\u6709\u7121\u3092\u78ba\u8a8d\u3059\u308b\u307e\u3067\u4f5c\u696d\u3092\u4fdd\u7559\u3057\u3066\u304f\u3060\u3055\u3044\u3002")
        unavailable = readiness.get("unavailable_tool_ids", [])
        if unavailable:
            return ("\u5fc5\u8981\u5de5\u5177\u300c" + "\u3001".join(unavailable)
                    + "\u300d\u304c\u89b3\u6e2c\u4e0a\u4e0d\u8db3\u3057\u3066\u3044\u307e\u3059\u3002\u5de5\u5177\u3092\u7528\u610f\u3059\u308b\u307e\u3067\u4f5c\u696d\u3092\u4fdd\u7559\u3057\u3066\u304f\u3060\u3055\u3044\u3002")
        return "\u4f5c\u696d\u6761\u4ef6\u306e\u6210\u7acb\u3092\u78ba\u8a8d\u3067\u304d\u307e\u305b\u3093\u3002\u5de5\u7a0b\u3068\u5fc5\u8981\u5de5\u5177\u3092\u6307\u5c0e\u8005\u306b\u78ba\u8a8d\u3059\u308b\u307e\u3067\u4f5c\u696d\u3092\u4fdd\u7559\u3057\u3066\u304f\u3060\u3055\u3044\u3002"

    def _stamp_assembly_reference(self, token):
        definition = self.assembly_definition
        if not definition or not definition.definition_id or not definition.version:
            return
        expected = {"definition_id":definition.definition_id, "version":definition.version}
        if "assembly_definition_ref" not in token:
            token["assembly_definition_ref"] = expected

    @staticmethod
    def _support_situation(fact):
        if not isinstance(fact, dict):
            return None
        failure = fact.get("related_failure")
        pose = fact.get("guidance", {}).get("pose_correction") or {}
        requirements = fact.get("workflow_requirements") or {}
        tool_readiness = requirements.get("tool_readiness", {})
        return {"kind": fact.get("kind"), "part": fact.get("part"), "phase":fact.get("phase"),
                "condition":fact.get("guidance", {}).get("problem"),
                "offset_cm":(fact.get("guidance", {}).get("correction") or {}).get("delta_cm"),
                "yaw_deg":(fact.get("guidance", {}).get("correction") or {}).get("yaw_deg"),
                "offset_m":pose.get("translation_delta_m"),
                "rotation_axis":pose.get("rotation_axis"),
                "rotation_angle_deg":pose.get("rotation_angle_deg"),
                "workflow_status":requirements.get("status"),
                "required_tool_ids":requirements.get("required_tool_ids", []),
                "tool_readiness":tool_readiness.get("status"),
                "definition_ref":requirements.get("definition_ref"),
                "problem": failure.get("action") if isinstance(failure, dict) else fact.get("kind"),
                "target": (failure.get("target_id") if isinstance(failure, dict)
                           else fact.get("target_id"))}

    @staticmethod
    def assess_situation(fact):
        """Keep observed events separate from the rule-based assistance assessment."""
        if not isinstance(fact, dict):
            return {"schema":"scene-token-support-assessment/1",
                    "observed":{"kind":"no_triggering_evidence","part":None,"evidence_ids":[]},
                    "inference":{"assistance_need":"not_indicated_by_current_events",
                                 "missing_information":[],"source":"event_rules",
                                 "causal_effect":"not_applicable"}}
        kind = fact.get("kind")
        missing = []
        if kind == "rejected":
            need = "support_needed"
            observed = "attachment_rejected"
            if not fact.get("part"):
                missing.append("target_part")
            guidance = fact.get("guidance", {})
            if not guidance.get("correction") and not (guidance.get("pose_correction") or {}).get("status") == "available":
                missing.append("position_or_orientation")
            if fact.get("priority_selection_required"):
                need = "expert_issue_selection_required"
        elif kind == "question":
            observed = "learner_question"
            if not fact.get("part"):
                need = "clarification_needed"
                missing.append("target_part")
            elif fact.get("count") and fact.get("detail_available") is False:
                need = "history_retrieval_needed"
                missing.append("complete_operation_history")
            else:
                need = "answer_or_clarify"
        elif kind == "interval":
            observed = "elapsed_interval"
            need = "optional_check_in"
        else:
            observed = kind or "unknown"
            need = "not_determined"
        coexisting = [dict(row) for row in fact.get("coexisting_failures", [])
                      if isinstance(row, dict) and row.get("status") == "observed"]
        current_evidence=set(fact.get("evidence",[]))
        if all(type(row.get("priority_rank")) is int for row in coexisting):
            coexisting.sort(key=lambda row:row["priority_rank"])
        else:
            coexisting.sort(key=lambda row:(row.get("event_id") not in current_evidence,
                row.get("age_s") if type(row.get("age_s")) in (int,float) else float("inf"),
                row.get("event_id") or ""))
        for index,row in enumerate(coexisting):
            row.setdefault("priority_reason", "triggering_observation" if row.get("event_id") in current_evidence
                           else "observed_recency")
            row.setdefault("age_s", (round(max(0.0,fact["current_at_s"]-row["at_s"]),3)
                           if type(fact.get("current_at_s")) in (int,float)
                           and type(row.get("at_s")) in (int,float) else None))
            row.setdefault("freshness", "fresh" if row["age_s"] is not None and
                           row["age_s"]<=SUPPORT_FAILURE_FRESHNESS_WINDOW_S
                           else "aging" if row["age_s"] is not None else "unknown")
            row["priority_rank"]=index+1
        priorities = [row.get("priority") for row in coexisting]
        workflow_linked = any(row.get("work_impact") not in
                              (None, "unknown", "not_in_current_workflow") for row in coexisting)
        observed_fact = {"kind":observed, "part":fact.get("part"),
                         "evidence_ids":list(fact.get("evidence", [])),
                         "coexisting_failures":coexisting}
        if fact.get("selected_issue_event_id"):
            observed_fact["selected_issue_event_id"] = fact["selected_issue_event_id"]
            observed_fact["selection_basis"] = deepcopy(fact.get("selection_basis"))
        if fact.get("target_id") is not None:
            observed_fact["target_id"] = fact["target_id"]
        return {"schema":"scene-token-support-assessment/1",
                "observed":observed_fact,
                "inference":{"assistance_need":need,"missing_information":missing,
                             "source":"event_rules",
                             "support_candidate_order":("workflow_impact_then_trigger_then_recency"
                                                         if workflow_linked else
                                                         "current_trigger_then_recent_failures"
                                                         if "current_trigger" in priorities else "current_trigger_only"),
                             "support_priority_basis":{"primary":("workflow_impact_when_definition_matches"
                                                                          if workflow_linked else "current_trigger"),
                                 "secondary":["current_trigger","observed_evidence","observation_recency"],
                                 "current_work_impact":("linked_to_current_definition" if workflow_linked
                                                        else "unknown_without_task_link"),
                                 "freshness_window_s":SUPPORT_FAILURE_FRESHNESS_WINDOW_S,
                                 "freshness_policy":"provisional_rule_not_empirically_tuned"},
                             "causal_effect":"not_applicable"}}

    def _matching_support_history(self, fact, limit=3):
        """Rank grounded precedents; similarity_score is a display heuristic, not a probability."""
        situation = self._support_situation(fact)
        if not situation:
            return []
        matches = []
        for recency, case in enumerate(self.support_history):
            prior = case.get("situation")
            if not isinstance(prior, dict) or not situation.get("part"):
                continue
            exact = prior == situation
            if exact:
                score = 1.0
                basis = ["all_situation_fields_match"]
                differences = []
            else:
                # Similar precedents must still concern the same observed problem,
                # part and target. A different target/definition is not transferable.
                core = ("kind", "part", "problem")
                if any(not situation.get(key) or prior.get(key) != situation.get(key)
                       for key in core):
                    continue
                if prior.get("target") != situation.get("target"):
                    continue
                current_definition = situation.get("definition_ref")
                prior_definition = prior.get("definition_ref")
                if current_definition and prior_definition and current_definition != prior_definition:
                    continue
                score = .55
                basis = ["same_problem", "same_part", "same_target"]
                differences = []
                for key, weight in (("phase", .10), ("condition", .10),
                                    ("workflow_status", .05), ("tool_readiness", .05),
                                    ("required_tool_ids", .05), ("definition_ref", .05)):
                    if prior.get(key) == situation.get(key):
                        score += weight
                        basis.append("same_" + key)
                    else:
                        differences.append(key)
                # Geometric differences remain explicit; they are never used to
                # assert that an old pose correction applies to this observation.
                for key in ("offset_cm", "yaw_deg", "offset_m", "rotation_axis",
                            "rotation_angle_deg"):
                    if prior.get(key) != situation.get(key):
                        differences.append(key)
                if "offset_cm" not in differences and "offset_m" not in differences:
                    score += .025
                    basis.append("same_position_correction")
                if "yaw_deg" not in differences and "rotation_angle_deg" not in differences:
                    score += .025
                    basis.append("same_rotation_correction")
            matches.append({"similarity":"exact_conditions" if exact else "similar_conditions",
                            "similarity_score":round(min(score, 1.0), 2),
                            "similarity_basis":basis,"differences":differences,
                            "reuse_policy":"editable_reference" if exact else "reference_only",
                            "applies_to":deepcopy(prior), "recency_index":recency,
                            **{key:case.get(key) for key in
                        ("support_id", "text", "decision", "result", "outcome_event",
                         "causal_effect", "evidence_ids", "issue_selection")}})
        matches.sort(key=lambda row:(-row["similarity_score"],-row["recency_index"]))
        for row in matches:
            row.pop("recency_index", None)
        return matches[:max(0, int(limit))]

    def _support_plan(self, token, fact, text, evidence):
        fact = fact or {}
        situation = self._support_situation(fact) or {}
        part = situation.get("part")
        guidance = (fact or {}).get("guidance") or {}
        target = guidance.get("expected_mount") if guidance.get("expected_part") == part else None
        if not guidance and situation.get("kind") != "rejected" and not (fact or {}).get("related_failure"):
            target = situation.get("target")
        points = {row.get("name"):row.get("xyz") for row in token.get("scene", {}).get("points", [])
                  if row.get("domain") == "object" and row.get("id")
                  and type(row.get("time")) in (float,int) and 0 <= token["at_s"] - row["time"] <= .5
                  and isinstance(row.get("xyz"),list) and len(row["xyz"]) == 3
                  and all(type(x) in (float,int) and math.isfinite(x) for x in row["xyz"])}
        part_position, target_position = points.get(part), points.get(target)
        def valid_position(value):
            return (isinstance(value, (list, tuple)) and len(value) == 3
                    and all(type(coordinate) in (int, float) and math.isfinite(coordinate)
                            for coordinate in value))
        pose = guidance.get("pose_correction")
        if isinstance(pose, dict) and pose.get("status") == "available":
            if not valid_position(part_position):
                observed = pc_guidance._token_object_pose(token, part)
                part_position = list(observed["pose"][0]) if observed else None
            if not valid_position(target_position):
                pose_target = pose.get("target_socket_position_m")
                target_position = list(pose_target) if valid_position(pose_target) else None
        observed_pose = (pc_guidance._token_object_pose(token, part)
                         if isinstance(pose, dict) and pose.get("status") == "available" else None)
        part_origin_target = pose.get("part_origin_target_m") if isinstance(pose, dict) else None
        target_rotation = pose.get("part_rotation_target_xyzw") if isinstance(pose, dict) else None
        part_rotation = list(observed_pose["pose"][1]) if observed_pose else None
        def valid_rotation(value):
            return (isinstance(value, (list, tuple)) and len(value) == 4
                    and all(type(component) in (int, float) and math.isfinite(component)
                            for component in value)
                    and sum(component * component for component in value) > 1e-6)
        has_rotations = valid_rotation(part_rotation) and valid_rotation(target_rotation)
        missing = self.assess_situation(fact)["inference"]["missing_information"]
        has_positions = valid_position(part_position) and valid_position(target_position)
        requirements = fact.get("workflow_requirements") or {}
        requirements_ready = not requirements or requirements.get("status") == "ready"
        if not requirements_ready:
            has_positions = False
            has_rotations = False
            missing = list(dict.fromkeys([*missing, "workflow_requirements:" +
                                          str(requirements.get("status", "unknown"))]))
            evidence = list(dict.fromkeys([*evidence,
                *([requirements.get("definition_evidence_id")]
                  if requirements.get("definition_evidence_id") else []),
                *requirements.get("tool_readiness", {}).get("evidence_ids", [])]))
        has_part_origin_target = has_positions and valid_position(part_origin_target)
        if has_positions:
            evidence = list(dict.fromkeys([*evidence, *[r["id"] for r in token["scene"]["points"]
                                   if r.get("name") in (part,target) and r.get("id")]]))
        if not valid_position(part_position):
            missing = list(dict.fromkeys([*missing, "observed_part_position"]))
        if target and not valid_position(target_position):
            missing = list(dict.fromkeys([*missing, "observed_target_position"]))
        return {"schema":"scene-token-support-plan/1",
                "attempted_target":situation.get("target"), "correction":guidance.get("correction"),
                "phase":situation.get("phase") or guidance.get("phase"),
                "pose_correction":deepcopy(guidance.get("pose_correction")),
                "pose_unavailable_reason":guidance.get("pose_unavailable_reason"),
                "assembly_definition_ref":deepcopy(
                    token.get("assembly_definition_ref")
                    or (guidance.get("pose_correction") or {}).get("assembly_definition_ref")),
                "workflow_requirements":deepcopy(requirements) if requirements else None,
                "assistance_need":self.assess_situation(fact)["inference"]["assistance_need"],
                "instruction_type":"expert_instruction",
                "target_part":part,"target_location":target,
                "steps":[text],"warning":None,
                "confirmation_question":text if (fact or {}).get("kind") == "question" else None,
                "missing_information":missing,"evidence_ids":list(evidence),
                "has_positions":has_positions,
                "coordinate_frame":token.get("coordinate_frame"),
                "part_position":({"x":part_position[0],"y":part_position[1],"z":part_position[2]}
                                 if has_positions and part_position is not None else None),
                "target_position":({"x":target_position[0],"y":target_position[1],"z":target_position[2]}
                                   if has_positions and target_position is not None else None),
                "has_part_origin_target":has_part_origin_target,
                "part_origin_target":({"x":part_origin_target[0],"y":part_origin_target[1],"z":part_origin_target[2]}
                                       if has_part_origin_target else None),
                "has_rotations":has_rotations,
                "part_rotation":({"x":part_rotation[0],"y":part_rotation[1],
                                   "z":part_rotation[2],"w":part_rotation[3]} if has_rotations else None),
                "target_rotation":({"x":target_rotation[0],"y":target_rotation[1],
                                    "z":target_rotation[2],"w":target_rotation[3]} if has_rotations else None)}

    def _unity_support_delivery(self, token, hint):
        plan = hint.get("support_plan") or {}
        processes = token.get("scene", {}).get("processes", [])
        active = plan.get("phase") or next((row.get("name") for row in processes
                                             if row.get("value") == "started"), None)
        has_positions = plan.get("has_positions") is True
        return {"schema":"scene-token-support-delivery/1","status":"guide" if has_positions else "hold",
                "worker_id":"pc-loop","session_id":token["session_id"],
                "clock_id":token["clock_id"],"sequence":len(self.unity_rows) or token["sequence"],
                "token_sequence":token["sequence"],"at_s":token["at_s"],
                "created_utc":hint.get("approved_at") or utc_now(),"support_id":hint["id"],
                "task_label":"PC assembly","part_label":plan.get("target_part"),
                "target_label":plan.get("target_location"),"phase":active or "unconfirmed",
                "target_part":plan.get("target_part"),
                "support_plan":deepcopy(plan),
                "assembly_definition_ref":deepcopy(plan.get("assembly_definition_ref")),
                "dialogue_action":"clarify" if not has_positions else "guide",
                "dialogue_text":hint["text"],"evidence_ids":hint["evidence"],
                "has_positions":has_positions,
                "coordinate_frame":plan.get("coordinate_frame"),
                "part_position":deepcopy(plan.get("part_position")) if has_positions else None,
                "target_position":deepcopy(plan.get("target_position")) if has_positions else None,
                "has_part_origin_target":plan.get("has_part_origin_target") is True,
                "part_origin_target":deepcopy(plan.get("part_origin_target"))
                                     if plan.get("has_part_origin_target") is True else None,
                "has_rotations":plan.get("has_rotations") is True,
                "part_rotation":deepcopy(plan.get("part_rotation"))
                                if plan.get("has_rotations") is True else None,
                "target_rotation":deepcopy(plan.get("target_rotation"))
                                  if plan.get("has_rotations") is True else None,
                "pose_correction":deepcopy(plan.get("pose_correction"))}

    def changed(self):
        self.rev+=1
        self.cv.notify_all()

    def commit_asr_transcript(self, role, source_version, text, pcm, started_utc=None,
                              completed_utc=None, elapsed_ms=None, *,
                              first_chunk_received_utc=None, last_chunk_received_utc=None,
                              client_audio_interval=None):
        """Append a finalized local-ASR transcript as an observed Scene Token event."""
        from run_scene_token_session import asr_backend
        if role not in ("learner", "coach") or not text or len(text) > 240:
            raise ValueError("Invalid voice transcript")
        with self.move_lock:
            with self.lock:
                if self.closed or self.trial.closed:
                    self.log("asr_transcript_dropped", role=role, session_closed=True)
                    return False
                state_version_at_commit=self.version
                utterance_id = "asr-" + uuid4().hex
                if self.unity_rows:
                    latest = self.rows[-1]
                    if latest["kind"] == "session_end":
                        return False
                    # Merge on the last observed Unity boundary. No microphone clock conversion.
                    rows = list(self.rows)
                    for action in ("start", "end", "speech_transcript"):
                        event = {k:latest[k] for k in ("schema","session_id","clock_id",
                                 "coordinate_frame","execution_mode","observed_at_s")}
                        event.update(sequence=len(rows)+1, event_id=f"{latest['session_id']}/{utterance_id}/{action}",
                                     kind="native" if action=="speech_transcript" else "speech",
                                     action=action, actor_id=role, utterance_id=utterance_id,
                                     known=True, server_asr_marker=True)
                        rows.append(event)
                    rows[-1]["evidence_note"] = text
                else:
                    self.trial.say(role, utterance_id, text)
                    rows = list(self.trial.observations)
                source = "windows_local_asr" if asr_backend() == "windows" else "whisper_cpp_local_asr"
                for row in rows[-3:]:
                    row["source"] = source
                transcript = rows[-1]
                transcript.update(audio_sha256=sha256(pcm).hexdigest(),
                                  audio_duration_s=len(pcm) / 32000,
                                  audio_capture_interval={
                                      "clock":"pcm-sample-clock/16000-hz",
                                      "start_offset_s":0.0,
                                      "end_offset_s":len(pcm)/32000,
                                      "duration_s":len(pcm)/32000,
                                      "sample_count":len(pcm)//2,
                                      "sample_rate_hz":16000,
                                      "first_chunk_received_utc":first_chunk_received_utc,
                                      "last_chunk_received_utc":last_chunk_received_utc,
                                      "boundary":"recording-clip; VAD onset/offset not calibrated"},
                                  recognition_confidence=None,
                                  recognition_started_utc=started_utc,
                                  recognition_completed_utc=completed_utc,
                                  recognition_elapsed_ms=elapsed_ms,
                                  speech_based_on_version=source_version,
                                  state_version_at_commit=state_version_at_commit)
                if client_audio_interval is not None:
                    transcript["audio_capture_interval"]["client_source"] = deepcopy(client_audio_interval)
            self.send(rows)
            from pc_voice import review_caption
            with self.lock:
                self.caption = dict(role=role, version=self.version, **review_caption(text))
                self.changed()
                self.log("asr_transcript_committed", role=role, event_id=transcript["event_id"],
                         sequence=transcript["sequence"], token_version=self.version,
                         audio_duration_s=transcript["audio_duration_s"],
                         audio_sha256=transcript["audio_sha256"])
            return True

    def log(self, kind, **data):
        with self.log_lock, (self.folder/"events.jsonl").open("ab") as f:
            f.write(encode(dict(kind=kind, time=utc_now(), **data))+b"\n")

    def analyze(self):
        while True:
            self.pending.wait()
            with self.lock:
                self.pending.clear()
                if self.closed:
                    return
                version, fact = self.version, self.fact
                generation = self.inference_generation
                input_basis = self.input_basis
                if not fact or self.ai != "pending":
                    continue
                cancel_event = Event()
                self.inference_cancel = cancel_event
            start = perf_counter()
            draft=None
            ai_trace=None
            candidate_origin="rule"
            try:
                requirements = fact.get("workflow_requirements") or {}
                if fact.get("kind") == "rejected" and requirements and requirements.get("status") != "ready":
                    # Work-definition facts can require a safe hold; unknown tool
                    # state is never promoted to a claim that the tool is absent.
                    choice="abstain"
                    draft=self._workflow_hold_text(requirements)
                    candidate_origin="workflow-requirement-rule"
                elif fact.get("priority_selection_required"):
                    # Do not send a novice a correction for the lower-ranked
                    # trigger while a different DAG-linked issue is primary.
                    choice="abstain"
                    candidate_origin="workflow-priority-hold"
                elif fact["kind"]=="question":
                    fact=dict(fact)
                    if fact["count"] and fact["part"]:
                        if input_basis == "integrated-token":
                            if fact.get("detail_available") and fact.get("grabs") is not None:
                                draft=context.rule(fact)
                            else:
                                draft = (f"{fact['part']}の操作回数は、共有されたScene Tokenに含まれていないため確認できません。"
                                         "熟練者に確認してください。")
                        else:
                            history=self.request("fetch",dict(version=version,part=fact["part"]))
                            if history["ids"] is not None:
                                fact.update(grabs=len(history["ids"]),evidence=fact["evidence"]+history["ids"])
                            draft=context.compose(fact) if self.infer is qwen else context.rule(fact)
                    else:
                        if self.infer is qwen:
                            try:
                                ai_trace=context.compose_with_trace(fact)
                                draft=ai_trace["text"]
                                candidate_origin=("local-ai-structured" if ai_trace.get("structured")
                                                 else "rule-fallback")
                            except Exception as exc:
                                ai_trace={"accepted":False,"text":None,"reason":"model_error",
                                          "error_type":type(exc).__name__}
                            if not draft and not (ai_trace and ai_trace.get("accepted")
                                                   and (ai_trace.get("structured") or {}).get("action") == "abstain"):
                                # Preserve the rejected model result for audit, but keep a
                                # grounded clarification available for expert review.
                                draft=context.rule(fact)
                                candidate_origin="rule-fallback"
                        else:
                            draft=context.rule(fact)
                    choice="question" if draft else "abstain"
                else:
                    choice=(self.infer(fact, cancel_event) if self.infer is qwen
                            else self.infer(fact))
                    candidate_origin="local-ai" if self.infer is qwen else "rule"
                    if choice == "check_socket" and fact["kind"] == "rejected" and fact.get("guidance"):
                        draft = fact["guidance"]["text"]
                if fact["kind"]!="question" and choice != {"rejected":"check_socket", "interval":"offer_help"}.get(fact["kind"]):
                    choice = "abstain"
            except Exception:
                choice = "unavailable"
            assessment = self.assess_situation(fact)
            with self.lock:
                stale = (self.closed or self.version != version or self.ai != "pending"
                         or self.inference_generation != generation)
                if self.inference_cancel is cancel_event:
                    self.inference_cancel = None
                candidate_evidence=list(fact.get("evidence", []))
                candidate_evidence.extend(fact.get("guidance", {}).get("evidence_ids", []))
                related_failure=fact.get("related_failure")
                if isinstance(related_failure,dict) and related_failure.get("event_id"):
                    candidate_evidence.append(related_failure["event_id"])
                candidate_evidence=list(dict.fromkeys(candidate_evidence))
                self.log("inference", version=version, stale=stale, choice=choice,
                         elapsed_ms=1000*(perf_counter()-start), ai_trace=ai_trace,
                         situation_assessment=assessment,
                         candidate_origin=candidate_origin if draft or choice in TEXT else None)
                if not stale:
                    self.ai = choice
                    if choice in TEXT or draft:
                        self.candidate = dict(text=draft or TEXT[choice], evidence=candidate_evidence,
                                              version=version, origin=candidate_origin)
                        requirements = fact.get("workflow_requirements") or {}
                        if requirements:
                            self.candidate["workflow_requirements"] = deepcopy(requirements)
                            definition_evidence = requirements.get("definition_evidence_id")
                            tool_evidence = requirements.get("tool_readiness", {}).get("evidence_ids", [])
                            self.candidate["evidence"] = list(dict.fromkeys([
                                *self.candidate["evidence"],
                                *([definition_evidence] if definition_evidence else []), *tool_evidence]))
                        self.candidate["situation_assessment"] = assessment
                        if fact.get("guidance"):
                            self.candidate["rendering"] = "validated_choice_and_workbench_rules"
                            self.candidate["grounding"] = fact["guidance"]
                        history_examples = self._matching_support_history(fact)
                        if history_examples:
                            self.candidate["history_examples"] = history_examples
                        if ai_trace and ai_trace.get("structured"):
                            self.candidate["analysis"] = ai_trace["structured"]
                    self.changed()

    def request(self, route, body):
        encode_started = perf_counter()
        raw = encode(body)
        encode_ms = 1000*(perf_counter()-encode_started)
        start = perf_counter()
        class MeasuredHTTPConnection(HTTPConnection):
            def __init__(self, *args, **kwargs):
                self.sent_wire_bytes=0
                super().__init__(*args, **kwargs)

            def send(self, data):
                self.sent_wire_bytes+=len(data.encode("iso-8859-1") if isinstance(data,str) else data)
                return super().send(data)

        c = MeasuredHTTPConnection("127.0.0.1", self.port, timeout=8)
        try:
            headers={"Content-Type":"application/json"}
            if self.remote_host:
                headers["X-Scene-Token-Key"] = self.access_key
            if getattr(self.request_options, "compact_ack", False):
                headers["Prefer"]="return=minimal"
            c.request("POST", "/"+route, raw, headers)
            response = c.getresponse()
            data = response.read()
            response_header_bytes=(len(f"HTTP/1.{response.version} {response.status} {response.reason}\r\n"
                                        .encode("iso-8859-1"))
                                   +sum(len(f"{name}: {value}\r\n".encode("iso-8859-1"))
                                        for name,value in response.getheaders())+2)
            request_header_bytes=max(0,c.sent_wire_bytes-len(raw))
            response_wire_bytes=response_header_bytes+len(data)
            self.log("http", route=route, status=response.status, request_body_bytes=len(raw),
                     response_body_bytes=len(data), body_bytes=len(raw)+len(data),
                     request_header_bytes=request_header_bytes,
                     response_header_bytes=response_header_bytes,
                     request_wire_bytes=c.sent_wire_bytes,
                     response_wire_bytes=response_wire_bytes,
                     http_header_bytes=request_header_bytes+response_header_bytes,
                     http_wire_bytes=c.sent_wire_bytes+response_wire_bytes,
                     encode_ms=encode_ms,
                     elapsed_ms=1000*(perf_counter()-start))
            if response.status != 200:
                raise ValueError(data.decode())
            return json.loads(data)
        finally:
            c.close()

    def send(self, rows, drop=False, *, compact_ack=False):
        with self.send_lock:
            return self._send(rows,drop,compact_ack=compact_ack)

    def _send(self, rows, drop=False, *, compact_ack=False):
        start = perf_counter()
        timing = {}
        with self.source_lock:
            if rows[:len(self.rows)] != self.rows:
                raise ValueError("Source rewrote the observation prefix")
            new_rows=rows[len(self.rows):]
            projection_started=perf_counter()
            packet=self.incremental_projection.append(new_rows)
            timing["incremental_packet_update_ms"]=1000*(perf_counter()-projection_started)
            f2_started=perf_counter()
            f2_state=self.incremental_f2.append(new_rows, packet)
            timing["incremental_f2_update_ms"]=1000*(perf_counter()-f2_started)
        token = capture(rows, timing, packet, f2_state, self.capture_index)
        self._stamp_assembly_reference(token)
        token["assembly_progress"] = pc_guidance.assembly_progress(
            token, self.workflow_definition)
        with self.source_lock, self.lock:
            offset=self.token["sequence"] if self.token else 0
            token["changes"]=[[r["sequence"],r["event_id"],r.get("action",r["kind"]),r.get("object_id")]
                for r in rows[offset:] if r["kind"] in ("operation","process","gap","speech")
                or r.get("action") in ("attachment_rejected","speech_transcript")]
            with (self.folder/"observations.jsonl").open("ab") as stream:
                for row in rows[len(self.rows):]:
                    stream.write(encode(row)+b"\n")
            checkpoint_path = self.folder / "f2-checkpoint.json"
            checkpoint_temp = self.folder / "f2-checkpoint.json.tmp"
            f2_state_checkpoint = self.incremental_f2.to_checkpoint()
            checkpoint_bytes = json.dumps(f2_state_checkpoint, ensure_ascii=False, sort_keys=True,
                                          separators=(",", ":"), allow_nan=False).encode("utf-8")
            checkpoint_document = {"schema":"pc-support-session-checkpoint/1",
                                   "f2_state":f2_state_checkpoint,
                                   "sha256":sha256(checkpoint_bytes).hexdigest()}
            checkpoint_temp.write_bytes(encode(checkpoint_document) + b"\n")
            os.replace(checkpoint_temp, checkpoint_path)
            self.rows, self.source = list(rows), token
            self.started[token["version"]] = start
            if len(self.started)>128:
                self.started.pop(next(iter(self.started)))
        self.log("capture", version=token["version"], sequence=len(rows),
                 elapsed_ms=1000*(perf_counter()-start), latest=token["event"], **timing)
        if drop:
            with self.lock:
                self.changed()
            self.log("dropped", version=token["version"])
            return
        # The common Scene Token is the localhost wire payload. Existing coaching
        # consumers still receive a compatibility view derived from this snapshot.
        adapter_started = perf_counter()
        with self.lock:
            forecast_history = deepcopy(self.support_history)
        integrated_source = deepcopy(token)
        integrated_source["workflow_preview"] = pc_guidance.preview(
            token, forecast_history, self.workflow_definition)
        integrated = from_pc_support(integrated_source)
        adapter_ms = 1000*(perf_counter()-adapter_started)
        with self.lock:
            support_record=deepcopy(self.support_record)
        if support_record:
            approved_sequence=support_record.get("approved_sequence",0)
            part=support_record.get("target_part")
            completed=next((row for row in reversed(new_rows)
                            if row.get("sequence",0)>approved_sequence
                            and row.get("kind")=="operation" and row.get("action")=="attach"
                            and row.get("object_id")==part),None)
            if completed:
                support_record.update(result="attached_after_approval",
                                      result_event_id=completed["event_id"],
                                      result_sequence=completed["sequence"],
                                      result_observed_at_s=completed["observed_at_s"],
                                      causal_effect="not_established")
                with self.lock:
                    self.support_record=deepcopy(support_record)
            integrated["layers"]["situation_dependent"]["support"]=tagged(support_record)
            integrated=validate_integrated(integrated)
        with self.lock:
            prior = deepcopy(self.integrated_wire_token)
        transport_started = perf_counter()
        route = integrated_transport_route(prior, integrated)
        if route == "integrated-token":
            payload = integrated
        elif route == "integrated-checkpoint":
            payload = {"token":integrated,
                       "checkpoint":make_integrated_checkpoint_document(integrated, rows, tail_limit=256)}
        else:
            payload = make_integrated_delta(prior, integrated)
        transport_build_ms = 1000*(perf_counter()-transport_started)
        payload_bytes = len(encode(payload))
        http_started = perf_counter()
        try:
            self.request_options.compact_ack = compact_ack
            try:
                result = self.request(route, payload)
            finally:
                self.request_options.compact_ack = False
        except (ValueError, TimeoutError, OSError) as exc:
            if route != "integrated-delta":
                raise
            # A missing/stale delta base is repaired with current state plus bounded history.
            payload = {"token":integrated,
                       "checkpoint":make_integrated_checkpoint_document(integrated, rows, tail_limit=256)}
            self.request_options.compact_ack = compact_ack
            try:
                result = self.request("integrated-checkpoint", payload)
            finally:
                self.request_options.compact_ack = False
            self.log("integrated_resync", sequence=integrated["identity"]["sequence"],
                     reason=str(exc), mode="checkpoint")
        self.log("integrated_send_timing", sequence=integrated["identity"]["sequence"], route=route,
                 adapter_ms=adapter_ms, delta_checkpoint_build_ms=transport_build_ms,
                 encoded_request_bytes=payload_bytes, http_roundtrip_ms=1000*(perf_counter()-http_started))
        if self.unity:
            receiver_path = self.unity/"receiver-unity.json"
            if token["valid"]:
                restore_started = perf_counter()
                restored = pc_receiver.restore(token)
                pc_receiver.write_unity(str(receiver_path), token, restored)
                self.log("unity_restore", version=token["version"],
                         elapsed_ms=1000*(perf_counter()-restore_started),
                         output_bytes=receiver_path.stat().st_size,
                         f2_spines=len(token["f2"]["target_order"]))
            else:
                receiver_path.unlink(missing_ok=True)
        return result

    def receive(self, token, *, fact_override=None, input_basis="pc-support/1", trigger_override=None):
        with self.lock:
            if token != self.source:
                raise ValueError("Outdated delivery")
            if self.token and token["sequence"] <= self.token["sequence"]:
                if (token["sequence"] == self.token["sequence"]
                        and token.get("version") == self.token.get("version")
                        and token.get("session_id") == self.token.get("session_id")):
                    return {"hint":deepcopy(self.hint), "idempotent_recovery":True}
                raise ValueError("Duplicate or reordered")
            if self.hint:
                support_case = None
                if self.support_record:
                    support_case = deepcopy(self.support_record)
                    outcome = token["event"]
                    matched_attach = (support_case.get("result") == "attached_after_approval"
                                      or outcome.get("action") == "attach"
                                      and outcome.get("object_id") == support_case.get("target_part")
                                      and token["sequence"] > support_case.get("approved_sequence", 0))
                    outcome_event = ({"event_id":support_case.get("result_event_id"), "action":"attach",
                                      "object_id":support_case.get("target_part")}
                                     if support_case.get("result") == "attached_after_approval" else deepcopy(outcome))
                    support_case.update(
                        result=("target_attached_after_support" if matched_attach else "follow_up_observed"),
                        outcome_event=outcome_event,
                        outcome_sequence=support_case.get("result_sequence", token["sequence"]),
                        causal_effect="not_established")
                    self.support_history.append(support_case)
                    self.support_history = self.support_history[-100:]
                self.log("clear", hint=self.hint, outcome=token["event"], version=token["version"],
                         support_case=support_case, attachments=token["attachments"],
                         processes=token["scene"]["processes"])
                if self.unity:
                    if token["event"].get("action") == "attach":
                        self.write_unity(token, None)
                    else:
                        (self.unity/"support-latest.json").unlink(missing_ok=True)
            self.recent.extend(token["changes"])
            if len(self.recent)>512:
                self.changes_lost=self.recent[-513][0]
                self.recent=self.recent[-512:]
            self.token, self.version = token, token["version"]
            self.observation_received_at = perf_counter()
            if self.voice_versions:
                self.voice_versions[next(reversed(self.voice_versions))] = perf_counter()
            self.voice_versions[self.version] = perf_counter()
            if len(self.voice_versions) > 256:
                self.voice_versions.popitem(last=False)
            if self.inference_cancel is not None:
                self.inference_cancel.set()
            self.inference_generation += 1
            self.caption=None
            self.fact = self._ground(token, fact_override if input_basis == "integrated-token" else facts(token))
            if self.fact and self.fact["kind"]=="question" and input_basis != "integrated-token":
                cell=token["attachments"].get(self.fact["part"])
                if cell:
                    self.fact.update(attached=cell[0]["attached"],evidence=self.fact["evidence"]+[cell[1]])
            self.changed()
            self.candidate = self.hint = self.detail = None
            self.ai = "idle"
            self.input_basis = input_basis
            should_infer = self.fact is not None if trigger_override is None else bool(trigger_override)
            if should_infer and self.fact and self.infer:
                self.ai = "pending"
                self.pending.set()
            self.log("received", token=token, fact=self.fact)
            return dict(version=self.version)

    def check(self, version):
        if not self.token or version != self.version or version != self.source["version"]:
            raise ValueError("Refresh the current observation")

    def write_unity(self, token, hint):
        if hint:
            message = self._unity_support_delivery(token, hint)
            message.update(schema="scene-token-work-support/1", reason="expert-approved-coaching")
        else:
            message = dict(schema="scene-token-work-support/1", worker_id="pc-loop",
                           session_id=token["session_id"], clock_id=token["clock_id"],
                           sequence=token["sequence"], at_s=token["at_s"], created_utc=utc_now(),
                           support_id=uuid4().hex, task_label="PC assembly", status="complete",
                           reason="expert-approved-coaching", dialogue_action="clarify",
                           dialogue_text="", evidence_ids=[])
        publish(self.unity/"support-latest.json", message)

    def decide(self, body):
        with self.lock:
            self.check(body["version"])
            if self._support_context_stale():
                raise ValueError("Support evidence expired; refresh the current observation")
            action = body["action"]
            if action not in ("approve","edit","reject","direct") or (action!="direct" and not self.candidate):
                raise ValueError("No current candidate")
            if self.hint or self.token["event"]["kind"]=="session_end":
                raise ValueError("Inactive decision")
            text = self.candidate["text"] if action=="approve" else body.get("text","").strip()
            if action!="reject":
                if not text or len(text)>240:
                    raise ValueError("Instruction must contain 1..240 characters")
                evidence = self.fact["evidence"] if self.fact else [self.token["event"]["event_id"]]
                if action in ("approve","edit"):
                    evidence=self.candidate["evidence"]
                support_plan = self._support_plan(self.token, self.fact, text, evidence)
                evidence = support_plan["evidence_ids"]
                hint = dict(id=uuid4().hex, version=self.version, evidence=evidence, text=text, approved_at=utc_now(),
                            support_plan=support_plan)
                if self.unity:
                    self.write_unity(self.token, hint)
                self.hint = hint
                part=(self.fact or {}).get("part")
                if not part and isinstance((self.fact or {}).get("related_failure"),dict):
                    part=self.fact["related_failure"].get("part")
                self.support_record=dict(support_id=hint["id"],target_part=part,text=text,
                                        evidence_ids=list(evidence),decision=action,
                                        approved_sequence=self.token["sequence"],
                                        approved_at=utc_now(),result="pending_observation",
                                        situation=self._support_situation(self.fact),
                                        support_plan=support_plan)
                if self.fact and self.fact.get("selected_issue_event_id"):
                    self.support_record["issue_selection"] = {
                        "event_id":self.fact["selected_issue_event_id"],
                        "basis":deepcopy(self.fact.get("selection_basis"))}
            self.log("decision", version=self.version, action=action, hint=self.hint, candidate=self.candidate)
            self.ai, self.candidate = "decided", None
            self.changed()
            return dict(hint=self.hint)

    def focus_issue(self, body):
        with self.lock:
            self.check(body["version"])
            if self.hint or not isinstance(self.fact, dict) or self.fact.get("kind") != "rejected":
                raise ValueError("No active attachment issue can be selected")
            event_id = body.get("event_id")
            if not isinstance(event_id, str) or not event_id:
                raise ValueError("An observed issue event ID is required")
            rows = self.fact.get("coexisting_failures", [])
            selected = next((row for row in rows if isinstance(row, dict)
                             and row.get("event_id") == event_id), None)
            if selected is None:
                raise ValueError("Issue is no longer part of the current observation")
            age_s = selected.get("age_s")
            effective_age_s = age_s + self._support_context_age_s() if type(age_s) in (int, float) else None
            if (effective_age_s is None or not math.isfinite(effective_age_s)
                    or effective_age_s < 0 or effective_age_s > SUPPORT_FAILURE_FRESHNESS_WINDOW_S
                    or selected.get("freshness") != "fresh"):
                raise ValueError("Issue evidence is stale; refresh the current observation")
            focused = {"kind":"rejected", "part":selected.get("part"),
                       "target_id":selected.get("target_id"), "evidence":[event_id],
                       "coexisting_failures":deepcopy(rows), "current_at_s":self.token.get("at_s"),
                       "selected_issue_event_id":event_id}
            focused = self._ground(self.token, focused)
            focused["priority_selection_required"] = False
            focused["selected_issue_event_id"] = event_id
            focused["selection_basis"] = {key:selected.get(key) for key in
                                           ("priority_rank", "work_impact", "priority_reason", "age_s")}
            if self.inference_cancel is not None:
                self.inference_cancel.set()
            self.inference_generation += 1
            self.fact = focused
            self.candidate = self.detail = None
            self.ai = "pending" if self.infer is not None else "idle"
            self.changed()
            if self.infer is not None:
                self.pending.set()
            self.log("issue_selected", version=self.version, event_id=event_id,
                     selection_basis=focused["selection_basis"], fact=focused)
            return {"version":self.version, "selected_issue_event_id":event_id}

    def _request_integrated_receiver(self, token):
        receiver = self.integrated_receiver
        try:
            if receiver is None:
                raise RuntimeError("integrated receiver process is not running")
            return receiver.request(token)
        except (RuntimeError, queue.Empty, OSError) as exc:
            if receiver is not None:
                try:
                    receiver.close()
                except OSError:
                    pass
            self.integrated_receiver = IntegratedReceiverProcess()
            self.log("integrated_receiver_restarted", reason=type(exc).__name__,
                     sequence=token.get("identity", {}).get("sequence"))
            # The receiver is stateless: replay the validated, fully materialized
            # Token once after recovery so no delta base is required.
            return self.integrated_receiver.request(token)

    def route(self, name, body):
        if name in ("voice","listen"):
            return self.voice.route(name,body)
        if name=="drawn":
            with self.lock:
                start = self.started.pop(body["version"],None)
                if start is not None:
                    sample_every=body.get("sample_every_updates",1)
                    if type(sample_every) is not int or not 1<=sample_every<=100:
                        sample_every=1
                    self.log("drawn",version=body["version"],stages=body.get("stages"),
                             sample_every_updates=sample_every,
                             elapsed_ms=1000*(perf_counter()-start))
            return {}
        if name=="assets":
            return self.assets
        if name=="token":
            return self.receive(body)
        if name in ("integrated-token", "integrated-delta", "integrated-checkpoint"):
            route_started = perf_counter()
            apply_started = route_started
            with self.lock:
                source = self.source
                if source is None:
                    raise ValueError("No active source snapshot")
                if name == "integrated-token":
                    wire_token = body
                elif name == "integrated-delta":
                    if self.integrated_wire_token is None:
                        raise ValueError("Cannot apply delta before an integrated snapshot")
                    wire_token = apply_integrated_delta(self.integrated_wire_token, body)
                else:
                    if set(body) != {"token", "checkpoint"}:
                        raise ValueError("Invalid integrated checkpoint envelope")
                    wire_token = apply_checkpoint_view(body["token"], body["checkpoint"])
                if wire_token["identity"]["session_id"] != source["session_id"]:
                    raise ValueError("Integrated token does not match the active source session")
                expected_source = deepcopy(source)
                expected_source["workflow_preview"] = pc_guidance.preview(
                    source, deepcopy(self.support_history), self.workflow_definition)
                expected = from_pc_support(expected_source)
                if self.support_record:
                    expected["layers"]["situation_dependent"]["support"]=tagged(self.support_record)
                    expected=validate_integrated(expected)
                received_layers = deepcopy(wire_token["layers"])
                for layer_name, field in (("base", "checkpoint_state"),
                                          ("history_summary", "checkpoint_tail")):
                    received_layers[layer_name].pop(field, None)
                if wire_token["transport"]["mode"] == "checkpoint":
                    received_layers["history_summary"].pop("operation_order_scope", None)
                    expected_layers = deepcopy(expected["layers"])
                    expected_layers["history_summary"].pop("operation_order_scope", None)
                else:
                    expected_layers = expected["layers"]
                if (wire_token["identity"] != expected["identity"]
                        or received_layers != expected_layers
                        or wire_token["extensions"] != expected["extensions"]):
                    raise ValueError("Integrated token does not match the current source snapshot")
                if name == "integrated-token" and canonical_json(wire_token) != canonical_json(expected):
                    raise ValueError("Integrated snapshot is not canonical for the active source")
                self.integrated_wire_token = deepcopy(wire_token)
                body = wire_token
                self.integrated_token = body
            apply_and_parent_check_ms = 1000*(perf_counter()-apply_started)
            receiver_started = perf_counter()
            receiver_result = self._request_integrated_receiver(body)
            receiver_process_ms = 1000*(perf_counter()-receiver_started)
            exchange = None
            detail_spec = receiver_result.get("detail_request")
            retrieval_status = {"status":"not_requested"}
            if detail_spec:
                request = make_detail_request(body, fields=detail_spec["fields"], query=detail_spec["query"])
                try:
                    response = self.request("detail-request", request)
                    enriched = apply_detail_response(body, request, response)
                    receiver_started = perf_counter()
                    receiver_result = self._request_integrated_receiver(enriched)
                    receiver_process_ms += 1000*(perf_counter()-receiver_started)
                    exchange = {"request":request,"response":response}
                    body = enriched
                    retrieval_status = {"status":"retrieved","event_count":len(response.get("fields",{}).get("events",[]))}
                except (ValueError, TimeoutError, OSError) as exc:
                    retrieval_status = {"status":"retrieval_failed","reason":str(exc)}
                    self.log("detail_retrieval_failed", request_id=request.get("request_id"), reason=str(exc))
            view = receiver_result["restored"]
            interpretation = receiver_result["interpretation"]
            candidate = receiver_result["support_candidate"]
            with self.lock:
                if self.source is not source:
                    raise ValueError("Source changed during integrated interpretation")
                self.integrated_token = body
                self.integrated_view = view
                self.integrated_interpretation = interpretation
                self.integrated_rule_candidate = candidate
                same_source_snapshot = (self.token == source)
            if same_source_snapshot:
                result = {"version":source["version"],"idempotent_recovery":True}
            else:
                result = self.receive(source, fact_override=interpretation["fact"],
                                      input_basis="integrated-token",
                                      trigger_override=interpretation["support_triggered"])
            self.log("integrated_receive_timing", sequence=body["identity"]["sequence"], route=name,
                     delta_and_parent_check_ms=apply_and_parent_check_ms,
                     receiver_process_ms=receiver_process_ms,
                     full_route_ms=1000*(perf_counter()-route_started),
                     detail_status=retrieval_status["status"])
            return dict(result, restored=view, interpretation=interpretation,
                        support_candidate=candidate, detail_exchange=exchange,
                        detail_retrieval=retrieval_status,
                        transport_mode=self.integrated_wire_token["transport"]["mode"])
        if name=="detail-request":
            with self.source_lock, self.lock:
                token = self.integrated_token
                if token is None:
                    raise ValueError("No integrated token is active")
                identity = token["identity"]
                if (body.get("session_id"), body.get("token_id"), body.get("sequence")) != (
                        identity["session_id"], identity["token_id"], identity["sequence"]):
                    raise ValueError("Detail request does not match the active token")
                events = detail_archive_events(self.rows,body)
                archive = {"session_id": identity["session_id"], "sequence": identity["sequence"],
                            "earliest_sequence": self.rows[0]["sequence"] if self.rows else 0,
                            "complete_through_sequence": self.rows[-1]["sequence"] if self.rows else 0,
                            "history_complete": bool(self.source.get("valid")),
                           "source": {"scene": {"events": events}, "speech": None, "f2": {}}}
            started = perf_counter()
            response = fulfill_from_archive(body, archive)
            self.log("detail_exchange", request_bytes=wire_bytes(body), response_bytes=wire_bytes(response),
                     elapsed_ms=1000*(perf_counter()-started), event_count=len(response["fields"].get("events", [])))
            return response
        if name=="decision":
            return self.decide(body)
        if name=="focus-issue":
            return self.focus_issue(body)
        if name=="history":
            with self.source_lock:
                if body["version"]!=self.source["version"] or body["part"] not in ("magnetic-leg","upper-board","board"):
                    raise ValueError("Unknown history scope")
                ids = [r["event_id"] for r in self.rows if r.get("action")=="grab" and
                       r["kind"]=="operation" and r.get("object_id")==body["part"]]
                return dict(version=body["version"], part=body["part"], ids=ids if self.source["valid"] else None)
        if name=="fetch":
            reply = self.request("history", body)
            with self.lock:
                self.check(reply["version"])
                self.detail = reply
                self.changed()
                return reply
        if name=="unity-observation":
            with self.move_lock:
                return self._unity_observation(body)
        if name=="unity-observations":
            if (not isinstance(body, dict) or set(body) != {"schema", "observations"}
                    or body.get("schema") != "unity-scene-observation-batch/1"):
                raise ValueError("Expected unity-scene-observation-batch/1")
            batch = body["observations"]
            if not isinstance(batch, list) or not 1 <= len(batch) <= 128:
                raise ValueError("Unity observation batch must contain 1..128 records")
            with self.move_lock:
                for row in batch:
                    result = self._unity_observation({"observation":row})
            result.update(batch_count=len(batch), batch_sequence_start=batch[0]["sequence"],
                          batch_sequence_end=batch[-1]["sequence"])
            return result
        return self._display_route(name, body)

    def _unity_observation(self, body):
        if not isinstance(body,dict):
            raise ValueError("Invalid Unity observation")
        row = body.get("observation",body)
        if (not isinstance(row,dict) or row.get("schema")!="unity-scene-observation/1"
                or "server_asr_marker" in row or type(row.get("sequence")) is not int):
            raise ValueError("Expected one unity-scene-observation/1 record")
        sequence = row["sequence"]
        if 1 <= sequence <= len(self.unity_rows):
            if row != self.unity_rows[sequence-1]:
                raise ValueError("Conflicting duplicate Unity observation")
            current = self.integrated_wire_token
            if current and current["identity"]["sequence"] == len(self.rows):
                return {"schema":"scene-token-ack/1","session_id":current["identity"]["session_id"],
                        "token_id":current["identity"]["token_id"],"sequence":len(self.rows),
                        "transport_mode":current["transport"]["mode"],"accepted":True,"duplicate":True}
            return self.send(list(self.rows), compact_ack=True)
        if sequence != len(self.unity_rows)+1:
            raise ValueError("Unity observation sequence gap; resend or start a new session")
        if self.rows and row.get("session_id") != self.rows[0]["session_id"]:
            raise ValueError("Unity observation session changed")
        merged = dict(row, sequence=len(self.rows)+1)
        try:
            return self.send([*self.rows, merged], compact_ack=True)
        finally:
            # A failed HTTP delivery can still have durably appended this row.
            if self.rows and self.rows[-1] is merged:
                self.unity_rows.append(deepcopy(row))

    def _display_route(self, name, body):
        if name=="unity-view":
            with self.lock:
                if not self.token or not self.token.get("valid"):
                    return {"schema":"pc-receiver-unity/2","session_id":"","sequence":0,"parts":[]}
                return pc_receiver.unity_document(self.token, pc_receiver.restore(self.token))
        if name=="unity-support-poll":
            with self.lock:
                if not self.hint or not self.token:
                    return {"schema":"scene-token-support-delivery/1","status":"none"}
                return self._unity_support_delivery(self.token, self.hint)
        if name=="state":
            with self.lock:
                if body.get("rev")==self.rev:
                    self.cv.wait_for(lambda:self.rev!=body["rev"] or self.closed,timeout=2)
                    if self.rev==body["rev"]:
                        return {}
                stale = self.token != self.source or self._support_context_stale()
                token=None if body.get("version")==self.version else self.token
                since=body.get("since",0)
                backlog=[] if not token else [x for x in self.recent if since<x[0]<=token["sequence"] and x not in token["changes"]]
                expert_view = (pc_receiver.expert_display(self.integrated_token)
                               if self.integrated_token is not None else None)
                response = dict(token=token,integrated_view=self.integrated_view,
                            integrated_expert_view=expert_view,
                            integrated_interpretation=self.integrated_interpretation,
                            integrated_rule_candidate=self.integrated_rule_candidate,
                            input_basis=self.input_basis,rev=self.rev,caption=self.caption,backlog=backlog,
                            history_incomplete=since<self.changes_lost, stale=stale, fact=self.fact, ai=self.ai, detail=self.detail,
                            candidate=None if stale else self.candidate, hint=None if stale else self.hint,
                            situation_assessment=self._current_situation_assessment(),
                            support_history=self._matching_support_history(self.fact),
                            unity=bool(self.unity))
                if expert_view is not None and "expert_view_version" in body:
                    response["workflow_readiness"] = deepcopy(
                        (self.token or {}).get("assembly_progress", {}))
                    expert_view["tracking"] = deepcopy(self.token.get("tracking", {}))
                    if body.get("display_only") is True:
                        response.pop("integrated_interpretation")
                        response.pop("integrated_rule_candidate")
                        if response.get("candidate"):
                            response.pop("situation_assessment")
                            response.pop("support_history")
                    forecast = dict(self.token.get("forecast") or {})
                    preview = pc_guidance.preview(self.token, self.support_history,
                                                  self.workflow_definition)
                    if preview:
                        forecast.update(schema="scene-token-forecast/1", preview=preview,
                                        delivery="expert_reference_only", automatic_instruction=False)
                    forecast_id = fingerprint(forecast)
                    if body.get("forecast_id") != forecast_id:
                        response.update(forecast=forecast, forecast_id=forecast_id)
                    if token is not None:
                        response["token"] = {"version":token["version"],
                                             "sequence":token["sequence"],
                                             "changes":deepcopy(token.get("changes", []))}
                    self.expert_view_history[expert_view["version"]] = deepcopy(expert_view)
                    while len(self.expert_view_history) > 128:
                        self.expert_view_history.popitem(last=False)
                    requested_version = body.get("expert_view_version")
                    base_view = self.expert_view_history.get(requested_version)
                    response["integrated_view"] = None
                    response["integrated_expert_view"] = None
                    if requested_version == expert_view["version"]:
                        response["expert_view_unchanged"] = True
                    elif base_view is not None:
                        response["integrated_expert_delta"] = pc_receiver.make_expert_view_delta(
                            base_view, expert_view)
                    else:
                        response["integrated_expert_view"] = expert_view
                        response["expert_view_resync"] = requested_version is not None
                return response
        if name=="move" and not self.unity and not self.unity_rows:
            with self.move_lock:
                self.check(body["version"])
                command=body["command"]
                if not (command.startswith("ask ") and 4<len(command)<=244) and command not in ("grab magnetic-leg","grab upper-board","move 0.5 0.5 0.5",
                                   "rotate 90","misalign","next","mount leg-socket","mount board-slot","release","wait","end"):
                    raise ValueError("Unsupported workbench operation")
                if command=="wait":
                    self.trial.command("wait 12")
                    self.trial.emit("native",action="interval_elapsed")
                else:
                    self.trial.command(command)
                ack=self.send(self.trial.observations, compact_ack=True)
                # Let a sequential action sender advance without a second /state
                # request solely to learn the version accepted by the next action.
                ack["version"]=self.version
                return ack
        raise ValueError("Unknown route")

    def start(self, port=0, host="127.0.0.1", advertise_host=None):
        app = self
        if host not in ("127.0.0.1", "localhost", "0.0.0.0"):
            raise ValueError("Bind to loopback or 0.0.0.0; use --advertise-host for the client address")
        if host == "0.0.0.0" and not advertise_host:
            raise ValueError("LAN binding requires an explicit --advertise-host address")
        self.remote_host = host == "0.0.0.0"
        self.advertise_host = advertise_host or "127.0.0.1"
        if self.remote_host:
            self.access_key = secrets.token_urlsafe(32)
        self.allowed_hosts = {"127.0.0.1", "localhost", self.advertise_host}
        self.integrated_receiver = IntegratedReceiverProcess()
        self.assets={}
        static={}
        for label,file in (("parts","metric"),("drone","airframe")):
            path=study.ROOT/"SceneTokenLogs"/("pc-coach-"+file+".json")
            if label=="parts" and not path.exists():
                path=path.with_name("pc-coach-meshes.json")
            if path.exists():
                data=path.read_bytes()
                key="/model/"+sha256(data).hexdigest()
                self.assets[label]=key
                static[key]=gzip.compress(data,compresslevel=2)
        self.move_lock = Lock()
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass

            def output(self, data, status=200, mime="application/json", model=False):
                try:
                    self.send_response(status)
                    self.send_header("Content-Type",mime)
                    self.send_header("Referrer-Policy","no-referrer")
                    self.send_header("X-Content-Type-Options","nosniff")
                    self.send_header("Cache-Control","private, max-age=31536000, immutable" if model else "no-store")
                    if model:
                        self.send_header("Content-Encoding","gzip")
                        self.send_header("Cross-Origin-Resource-Policy","same-origin")
                    self.send_header("Content-Length",str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    # A long-polling browser may close/reload while a response is ready.
                    pass

            def reject_post(self):
                # Drain small denied request bodies before closing the HTTP/1.0
                # connection. Otherwise clients can observe a TCP reset instead
                # of the intended 403 when unread bytes remain in the socket.
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                except (TypeError, ValueError):
                    size = 0
                if 0 < size <= 65536:
                    previous_timeout = self.connection.gettimeout()
                    try:
                        self.connection.settimeout(1.0)
                        self.rfile.read(size)
                    except (OSError, TimeoutError):
                        self.close_connection = True
                    finally:
                        self.connection.settimeout(previous_timeout)
                return self.output(b"{}",403)

            def do_GET(self):
                parsed=urlsplit(self.path)
                host_header=self.headers.get("Host","")
                host_name=host_header.rsplit(":",1)[0].strip("[]")
                if host_name not in app.allowed_hosts:
                    return self.output(b"",403)
                if app.remote_host and parsed.path not in ("/pc_audio.js","/pc_mic.js"):
                    supplied=parse_qs(parsed.query).get("key",[""])[0]
                    if not secrets.compare_digest(supplied,app.access_key):
                        return self.output(b"",403)
                if parsed.path in static:
                    data=static[parsed.path]
                    app.log("browser",route="model",body_bytes=len(data))
                    return self.output(data,model=True)
                if parsed.path in ("/pc_audio.js","/pc_mic.js"):
                    return self.output(Path(__file__).with_name(parsed.path[1:]).read_bytes(),200,"text/javascript")
                if parsed.path not in ("/","/learner"):
                    return self.output(b"",404)
                self.output(Path(__file__).with_suffix(".html").read_bytes(),200,"text/html; charset=utf-8")

            def do_POST(self):
                host_header=self.headers.get("Host","")
                host_name=host_header.rsplit(":",1)[0].strip("[]")
                origin=self.headers.get("Origin")
                if host_name not in app.allowed_hosts or self.headers.get("Content-Type")!="application/json":
                    return self.reject_post()
                if app.remote_host:
                    expected_origin="http://"+host_header
                    if (self.headers.get("X-Scene-Token-Key","")!=app.access_key
                            or origin not in (None,expected_origin)):
                        return self.reject_post()
                else:
                    origin="http://127.0.0.1:"+str(app.port)
                    if self.headers.get("Origin",origin)!=origin or host_header!=origin[7:]:
                        return self.reject_post()
                try:
                    size = int(self.headers.get("Content-Length","0"))
                    if not 0<size<=2000000:
                        raise ValueError("Invalid size")
                    route=self.path[1:]
                    result_object=app.route(route,json.loads(self.rfile.read(size)))
                    if (self.headers.get("Prefer")=="return=minimal"
                            and route in ("integrated-token","integrated-delta","integrated-checkpoint")):
                        token=app.integrated_wire_token
                        result_object={"schema":"scene-token-ack/1",
                                       "session_id":token["identity"]["session_id"],
                                       "token_id":token["identity"]["token_id"],
                                       "sequence":token["identity"]["sequence"],
                                       "transport_mode":token["transport"]["mode"],
                                       "accepted":True}
                    result=encode(result_object)
                    if self.headers.get("Origin"):
                        app.log("browser",route=self.path[1:],body_bytes=size+len(result))
                    if route in ("unity-observation","unity-support-poll"):
                        app.log("unity_http",route=route,request_body_bytes=size,
                                response_body_bytes=len(result),body_bytes=size+len(result))
                    self.output(result)
                except (KeyError,ValueError,TypeError,IndexError,AttributeError) as exc:
                    self.output(encode(dict(error=str(exc))),409)
        self.server = ThreadingHTTPServer((host,port),Handler)
        self.port = self.server.server_port
        Thread(target=self.server.serve_forever,kwargs={"poll_interval":.05},daemon=True).start()
        self.voice.start()
        endpoint = f"http://{self.advertise_host}:{self.port}"
        if self.resume_rows:
            archived = self.resume_rows
            self.resume_rows = []
            self.send(archived)
            self.log("session_resumed", sequence=len(archived),
                     f2_checkpoint_status=self.resume_checkpoint_status)
        return endpoint

    def stop(self):
        with self.lock:
            self.closed=True
            if self.inference_cancel is not None:
                self.inference_cancel.set()
            self.changed()
        self.pending.set()
        server = getattr(self, "server", None)
        if server is not None:
            server.shutdown()
            server.server_close()
        self.worker.join(timeout=5)
        if self.worker.is_alive():
            raise RuntimeError("AI analysis worker did not stop within 5 seconds")
        if self.integrated_receiver is not None:
            self.integrated_receiver.close()
            self.integrated_receiver = None
        self.voice.close()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-ai",action="store_true")
    parser.add_argument("--synthetic-head",action="store_true",help="PC demonstration only")
    parser.add_argument("--unity-live",action="store_true",help="Accept Unity observations/state polls over this session HTTP endpoint")
    parser.add_argument("--port",type=int,default=0,help="HTTP session port (0 selects an available port)")
    parser.add_argument("--host",default="127.0.0.1",choices=("127.0.0.1","localhost","0.0.0.0"),
                        help="Bind to loopback by default; use 0.0.0.0 only for an explicit LAN session")
    parser.add_argument("--advertise-host",help="LAN IP/host clients use when --host=0.0.0.0")
    parser.add_argument("--f2-order-tail",type=int,default=F2_ORDER_TAIL,
                        help=f"Per-part operation order retained in Scene Token (default: {F2_ORDER_TAIL})")
    parser.add_argument("--resume-folder",type=Path,
                        help="Resume a prior PC support session from its folder and observation archive")
    args=parser.parse_args()
    folder=(args.resume_folder if args.resume_folder else
            study.ROOT/"SceneTokenLogs"/datetime.now().strftime("pc-loop-%Y%m%d-%H%M%S-%f"))
    unity_folder = folder/"unity" if args.unity_live else None
    app=Session(folder,None if args.no_ai else qwen,unity=unity_folder,
                f2_order_tail=args.f2_order_tail,resume=bool(args.resume_folder))
    if unity_folder:
        unity_folder.mkdir(exist_ok=args.resume_folder is not None)
    endpoint=app.start(args.port,args.host,args.advertise_host)
    features={"ai_enabled":app.infer is not None,
              "whisper_ready":bool(app.voice.whisper_url),
              "unity_live":bool(unity_folder),
              "audio_relay":True}
    if app.remote_host:
        print(json.dumps({"session_url":endpoint+"/?key="+app.access_key,
                          "learner_url":endpoint+"/learner?key="+app.access_key,
                          "unity_endpoint":endpoint,"access_key":app.access_key,
                          "features":features,"session_folder":str(folder)},ensure_ascii=True),flush=True)
    else:
        print(json.dumps({"session_url":endpoint+"/","learner_url":endpoint+"/learner",
                          "unity_endpoint":endpoint,"features":features,
                          "session_folder":str(folder)},ensure_ascii=True),flush=True)
    try:
        if args.synthetic_head:
            context.demo_pose(app.trial)
        if not args.unity_live and not args.resume_folder:
            app.send(app.trial.observations)
        Event().wait()
    finally:
        app.stop()
