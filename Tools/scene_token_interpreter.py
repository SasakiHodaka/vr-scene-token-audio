"""Shared, label-blind interpretation of integrated Scene Tokens.

This module handles schema values, observed facts, task requirements, derived
relations and support candidates. Gold labels and case IDs are never inputs.
Evaluation question projection is exposed separately from runtime support.
"""
from copy import deepcopy
import math
import re

from scene_token_integrated import validate_integrated


def _value(tag, default=None):
    return tag.get("value", default) if isinstance(tag, dict) and tag.get("status") == "observed" else default


def _layer_value(layer, key, default=None):
    return _value(layer.get(key, {}), default)


def _speech_text(raw, latest):
    if not isinstance(raw, dict):
        return None
    if isinstance(raw.get("text"), str):
        return raw["text"]
    latest_id = latest.get("event_id") if isinstance(latest, dict) else None
    for row in raw.values():
        if (isinstance(row, list) and len(row) >= 2 and row[1] == latest_id
                and isinstance(row[0], dict) and isinstance(row[0].get("text"), str)):
            return row[0]["text"]
    return None


def _part_state(state):
    """Return only metrically explicit part state; never reinterpret scene xyz units."""
    if not isinstance(state, dict):
        return {}
    parts = state.get("parts")
    if isinstance(parts, dict):
        return deepcopy(parts)
    return {}


def _events(detail):
    return deepcopy(detail) if isinstance(detail, list) else []


def _resolve_target(text, speech, context, latest, now):
    if not text:
        return {"status": "not_applicable"}
    summary=context.get("summary", {}) if isinstance(context.get("summary", {}),dict) else {}
    # An explicit ID is accepted only when that ID is actually present in the
    # observed candidate/held/operation context.
    held = context.get("held_parts", speech.get("held_parts", []))
    if isinstance(held, dict):
        held_ids = list(held)
        held_evidence = held
    elif isinstance(held, list):
        held_ids = [row.get("part") if isinstance(row, dict) else row for row in held]
        held_evidence = {row.get("part"): row.get("event_id") for row in held if isinstance(row, dict)}
    else:
        held_ids, held_evidence = [], {}
    current = summary.get("current_target") or context.get("current_target")
    current_id = current.get("part") if isinstance(current, dict) else None
    mentioned = [part for part in set(held_ids + list(speech.get("candidate_parts", [])) + ([current_id] if current_id else []))
                 if isinstance(part, str) and part and part in text]
    if len(mentioned) == 1:
        part = mentioned[0]
        evidence=[held_evidence[part]] if held_evidence.get(part) else []
        evidence.extend(speech.get("evidence_ids", []))
        if speech.get("event_id"): evidence.append(speech["event_id"])
        return {"status":"inferred","part_id":part,"basis":"explicit_observed_identifier",
                "evidence_ids":list(dict.fromkeys(evidence))}
    if (isinstance(latest, dict) and latest.get("speech_based_on_version")
            and latest.get("state_version_at_commit") != latest["speech_based_on_version"]):
        return {"status":"abstained", "reason":"work_state_changed_during_asr",
                "evidence_ids":[latest["event_id"]] if latest.get("event_id") else []}
    if speech.get("ambiguous") or len(speech.get("candidate_parts", [])) > 1:
        return {"status":"abstained","reason":"multiple_observed_candidates","evidence_ids":speech.get("evidence_ids", [])}
    candidates = speech.get("candidate_parts", [])
    if len(candidates) == 1:
        return {"status":"inferred","part_id":candidates[0],"basis":"single_observed_candidate",
                "evidence_ids":list(dict.fromkeys(speech.get("evidence_ids", [])+([speech["event_id"]] if speech.get("event_id") else [])))}
    is_deictic = any(word in text for word in ("これ", "それ", "ここ", "この", "こっち", "こちら", "今の"))
    count_query = bool(re.search(r"何回|何度|回数", text))
    if (is_deictic or count_query) and len(set(held_ids)) == 1:
        part = held_ids[0]
        event_id = held_evidence.get(part)
        return {"status":"inferred","part_id":part,"basis":"single_observed_held_part",
                "evidence_ids":list(dict.fromkeys(([event_id] if event_id else [])+speech.get("evidence_ids", [])+([speech["event_id"]] if speech.get("event_id") else [])))}
    if (is_deictic or count_query) and current_id:
        observed_at = current.get("at_s", now) if isinstance(current, dict) else now
        if type(observed_at) in (int, float) and 0 <= now - observed_at <= 5:
            event_id = current.get("event_id")
            return {"status":"inferred","part_id":current_id,"basis":"recent_observed_operation",
                    "evidence_ids":[event_id] if event_id else []}
    attachment_issue=any(word in text for word in ("入ら", "はまら", "嵌まら", "付かな", "つかな", "取付", "取り付け", "固定でき"))
    if is_deictic and attachment_issue:
        recent=context.get("recent_rejections", summary.get("recent_rejections", []))
        eligible=[row for row in recent if isinstance(row,dict) and row.get("part")
                  and row.get("event_id") and type(row.get("at_s")) in (int,float)
                  and 0 <= now-row["at_s"] <= 5]
        if len({row["part"] for row in eligible})==1 and eligible:
            row=max(eligible,key=lambda item:item["at_s"])
            return {"status":"inferred","part_id":row["part"],"basis":"recent-observed-attachment-rejection",
                    "evidence_ids":[row["event_id"]]}
    return {"status":"abstained","reason":"no_unique_observed_target","evidence_ids":speech.get("evidence_ids", [])}


def interpret_scene_token(token):
    """Extract canonical information and derive supported relations from a Token."""
    validate_integrated(token)
    identity, layers = token["identity"], token["layers"]
    base_layer = layers["base"]
    base_state = _layer_value(base_layer, "state", {}) or {}
    base_processes = _layer_value(base_layer, "processes")
    base_catalog = _layer_value(base_layer, "catalog")
    process_work_tag = (base_processes.get("active_work_requirements", {})
                        if isinstance(base_processes, dict) else {})
    work_requirements = _value(process_work_tag)
    if isinstance(base_state.get("scene"), dict):
        scene = _value(base_state["scene"], {}) or {}
        attachments = _value(base_state.get("attachments", {}), {}) or {}
        rotations = _value(base_state.get("rotation", {}), {}) or {}
    else:
        scene, attachments, rotations = {}, {}, {}
    history_layer = layers["history_summary"]
    situation_layer = layers["situation_dependent"]
    detail_layer = layers["on_demand_detail"]
    history = {name:_layer_value(history_layer, name) for name in (
        "operation_order", "operation_counts", "latest_event", "previous_event_id", "checkpoint_tail")}
    history["operation_order_scope"] = _layer_value(history_layer, "operation_order_scope")
    situation = {name:_layer_value(situation_layer, name) for name in (
        "failures", "stalls", "speech", "support", "relations", "forecast")}
    detail = {name:_layer_value(detail_layer, name) for name in ("events", "evidence", "references")}
    events = _events(detail.get("events"))
    state_parts = _part_state(base_state)
    speech = situation.get("speech") if isinstance(situation.get("speech"), dict) else {}
    context = speech.get("speech_context", {}) if isinstance(speech, dict) else {}
    if not isinstance(context, dict):
        context = {}
    summary = speech.get("speech_summary", {}) if isinstance(speech, dict) else {}
    if not isinstance(summary, dict):
        summary = {}
    merged_context = {**context, "summary":summary}
    latest = history.get("latest_event")
    utterance = _speech_text(speech.get("speech", speech), latest)
    target = _resolve_target(utterance, speech, merged_context, latest, identity["observed_at_s"])
    if utterance and _value(identity.get("coordinate_frame")) == "simulated_workbench":
        from pc_live_context import PARTS, subject
        if any(label in utterance or key in utterance for key,label in PARTS.items()):
            part = subject(utterance)
            ids = [p["id"] for p in scene.get("points", []) if isinstance(p,dict)
                   and p.get("domain")=="object" and p.get("name")==part and p.get("id")]
            if part and len(ids)==1:
                if target.get("part_id") == part:
                    ids = list(dict.fromkeys([*ids, *target.get("evidence_ids", [])]))
                target = dict(status="inferred", part_id=part, basis="explicit_observed_workbench_label",
                              evidence_ids=ids)
            else:
                target = dict(status="abstained",reason="ambiguous_or_unobserved_label",evidence_ids=[])
    failure_rows = situation.get("failures") if isinstance(situation.get("failures"), list) else []
    failure_rows = deepcopy(failure_rows)
    detail_failures = [event for event in events if event.get("action") in ("attachment_rejected", "attach_rejected")
                       or event.get("event_type") in ("attachment_rejected", "attach_rejected")]
    known_failure_ids = {row.get("event_id") for row in failure_rows if isinstance(row, dict)}
    failure_rows.extend(row for row in detail_failures if row.get("event_id") not in known_failure_ids)
    relations = situation.get("relations") if isinstance(situation.get("relations"), dict) else {}
    work_requirements = work_requirements if isinstance(work_requirements, dict) else None
    targets_m = relations.get("target_positions_m", {}) if isinstance(relations, dict) else {}
    target_yaw = relations.get("target_yaw_deg", {}) if isinstance(relations, dict) else {}
    derived_positions = {}
    for part, target_position in targets_m.items() if isinstance(targets_m, dict) else ():
        actual = state_parts.get(part, {}).get("position_m")
        if (isinstance(actual, list) and isinstance(target_position, list) and len(actual) == len(target_position)
                and all(type(v) in (int, float) and math.isfinite(v) for v in actual + target_position)):
            delta = [round(float(goal)-float(value), 9) for value, goal in zip(actual, target_position)]
            derived_positions[part] = {"status":"offset_detected" if any(delta) else "at_target",
                                       "current_position_m":actual,"required_position_m":target_position,
                                       "translation_to_target_m":delta,
                                       "distance_to_target_m":math.sqrt(sum(value*value for value in delta)),
                                       "evidence_ids":relations.get("evidence_ids", [])}
    derived_yaw = {}
    for part, goal in target_yaw.items() if isinstance(target_yaw, dict) else ():
        actual = state_parts.get(part, {}).get("yaw_deg")
        if type(actual) in (int, float) and type(goal) in (int, float):
            delta = (float(goal)-float(actual)+180)%360-180
            derived_yaw[part] = {"status":"offset_detected" if abs(delta)>1e-9 else "at_target",
                                 "current_yaw_deg":actual,"required_yaw_deg":goal,
                                 "rotation_to_target_deg":delta,"evidence_ids":relations.get("evidence_ids", [])}
    operation_counts = history.get("operation_counts") if isinstance(history.get("operation_counts"), dict) else {}
    count_coverage = operation_counts.get("coverage", {})
    counts_complete = (isinstance(count_coverage, dict)
                       and count_coverage.get("complete") is True)
    if not counts_complete:
        operation_counts = {}
    failures_by_part = operation_counts.get("failure_counts", {})
    if not isinstance(failures_by_part, dict):
        failures_by_part = {}
    event_ids = operation_counts.get("evidence_ids", [])
    operation_order = history.get("operation_order")
    checkpoint_tail = history.get("checkpoint_tail")
    if operation_order is None and isinstance(checkpoint_tail, list):
        operation_order = [row.get("part_id") for row in checkpoint_tail
                           if isinstance(row, dict) and row.get("part_id")]
    latest_rejection = next((row for row in reversed(failure_rows) if isinstance(row, dict)), None)
    # Keep failures separate from causal explanations: a refusal is an observed
    # event, but it does not establish why the assembly failed.
    fact = None
    if (isinstance(latest, dict) and latest.get("action") == "speech_transcript"
            and latest.get("actor_id", "learner") == "learner" and utterance):
        part = target.get("part_id") if target.get("status") == "inferred" else None
        count_question = bool(re.search(r"何回|何度|回数", utterance))
        past_operation_question = bool(re.search(r"前に|以前|どの操作|何をした|どんな操作|履歴", utterance))
        evidence = [latest.get("event_id")] if latest.get("event_id") else []
        evidence.extend(target.get("evidence_ids", []))
        fact = {"kind":"question","text":utterance,"part":part,
                "target_basis":target.get("basis", "unresolved"),"count":count_question,
                "past_operation_question":past_operation_question,
                "evidence":list(dict.fromkeys(evidence)),"related_failure":None,
                "input_basis":"integrated-token"}
        if part:
            fact["related_failure"] = next((row for row in reversed(failure_rows)
                if row.get("part")==part and type(row.get("at_s")) in (int,float)
                and 0 <= identity["observed_at_s"]-row["at_s"] <= 5), None)
    elif latest_rejection and isinstance(latest, dict):
        active_failures = [row for row in situation.get("failures", [])
                           if isinstance(row, dict) and row.get("event_id")]
        current_failure_id = latest_rejection.get("event_id")
        coexisting = [dict(row, status="observed",
                           priority=("current_trigger" if row.get("event_id") == current_failure_id
                                     else "coexisting"))
                      for row in active_failures]
        fact = {"kind":"rejected","part":latest_rejection.get("part"),
                "target_id":latest_rejection.get("target_id"),
                "evidence":[latest_rejection["event_id"]] if latest_rejection.get("event_id") else [],
                "coexisting_failures":coexisting,
                "input_basis":"integrated-token"}
    latest_time_for_idle = latest.get("at_s", latest.get("time_s")) if isinstance(latest, dict) else None
    idle_for_fact = (max(0.0, float(identity["observed_at_s"]) - float(latest_time_for_idle))
                     if type(latest_time_for_idle) in (int, float) and math.isfinite(latest_time_for_idle)
                     else None)
    if (fact is None and isinstance(latest, dict)
            and ((latest.get("action") == "interval_elapsed"
                  and type(situation.get("stalls")) in (int, float) and situation["stalls"] >= 10)
                 or (idle_for_fact is not None and idle_for_fact >= 10))):
        stalls = situation.get("stalls")
        previous = history.get("previous_event_id")
        previous_id = previous if isinstance(previous, str) else None
        fact = {"kind":"interval","seconds":stalls if type(stalls) in (int, float) else idle_for_fact,
                "evidence":list(dict.fromkeys(value for value in
                    (previous_id, latest.get("event_id")) if value)),
                "input_basis":"integrated-token"}
    # Data extracted from the scene must retain provenance labels.
    observed = {"state":deepcopy(base_state),"latest_event":deepcopy(latest),
                "operation_order":deepcopy(operation_order),
                "operation_counts":deepcopy(operation_counts),"failures":failure_rows,
                "utterance":utterance,"speech":deepcopy(speech),"support":deepcopy(situation.get("support")),
                "speech_target":target,
                "detail_events":events}
    requirements = {"target_positions_m":deepcopy(targets_m),"target_yaw_deg":deepcopy(target_yaw),
                    "work_requirements":deepcopy(work_requirements),
                    "future_work":deepcopy(situation_layer.get("forecast", {"status":"not_acquired"})),
                    "provenance":"base.processes.active_work_requirements is derived from the versioned AssemblyDefinition, not an observed fact"}
    now = identity["observed_at_s"]
    latest_time = latest.get("at_s", latest.get("time_s")) if isinstance(latest, dict) else None
    idle_duration = (max(0.0, float(now) - float(latest_time))
                     if type(latest_time) in (int, float) and math.isfinite(latest_time)
                     else None)
    conflicts = None
    speech_target = speech.get("attention_target")
    operation_target = speech.get("operation_target")
    if isinstance(speech_target, str) and isinstance(operation_target, str):
        conflicts = {"status":"conflict" if speech_target != operation_target else "consistent",
                     "speech_target":speech_target,"operation_target":operation_target,
                     "evidence_ids":deepcopy(speech.get("evidence_ids", []))}
    selected_part = (base_state.get("selected_part") or base_state.get("operation_target")
                     if isinstance(base_state, dict) else None)
    required_part = None
    for source in (base_catalog, base_processes, relations):
        if isinstance(source, dict):
            required_part = source.get("required_part_id") or source.get("next_required_part")
            if required_part:
                break
    selection_check = {"status":"not_assessable","selected_part":selected_part,
                       "required_part":required_part}
    if isinstance(selected_part, str) and isinstance(required_part, str):
        selection_check["status"] = "matches" if selected_part == required_part else "wrong_part"
    required_order = None
    for source in (base_catalog, base_processes, relations):
        if isinstance(source, dict):
            required_order = source.get("required_operation_order") or source.get("required_order")
            if isinstance(required_order, list):
                break
    order_check = {"status":"not_assessable" if not isinstance(operation_order, list)
                   or not isinstance(required_order, list)
                   or history.get("operation_order_scope") != "session_spine" else
                   ("matches" if operation_order == required_order else "mismatch"),
                   "observed_order":deepcopy(operation_order),
                   "observed_scope":deepcopy(history.get("operation_order_scope")),
                   "required_order":deepcopy(required_order),
                   "evidence_ids":deepcopy(event_ids)}
    repeated_failures = []
    for part, count in failures_by_part.items():
        if isinstance(part, str) and type(count) is int and count >= 2:
            repeated_failures.append({"part_id":part,"count":count,
                                      "evidence_ids":deepcopy(event_ids)})
    failure_events_by_part = {}
    for row in failure_rows:
        if isinstance(row, dict) and isinstance(row.get("part"), str):
            failure_events_by_part.setdefault(row["part"], []).append(row)
    for part, rows in failure_events_by_part.items():
        if len(rows) >= 2 and not any(item["part_id"] == part for item in repeated_failures):
            repeated_failures.append({"part_id":part,"count":len(rows),
                                      "evidence_ids":[row.get("event_id") for row in rows if row.get("event_id")]})
    support = situation.get("support") if isinstance(situation.get("support"), dict) else None
    support_outcome = {"status":"not_observed"}
    if support:
        support_outcome = {"status":support.get("result", support.get("instruction_status", "observed")),
                           "support_id":support.get("support_id"),
                           "target_part":support.get("target_part"),
                           "evidence_ids":deepcopy(support.get("evidence_ids", []))}
    requirements["processes"] = deepcopy(base_processes)
    requirements["catalog"] = deepcopy(base_catalog)
    derived = {"position_relations":derived_positions,"orientation_relations":derived_yaw,
               "selection_check":selection_check,"operation_order_check":order_check,
               "repeated_failures":repeated_failures,
               "idle_duration_s":idle_duration,"speech_target_relation":conflicts,
               "support_outcome":support_outcome,"failure_cause":"unconfirmed"}
    detail_coverage = token.get("extensions", {}).get("detail_coverage")
    detail_query = token.get("extensions", {}).get("detail_query")
    detail_complete = bool(isinstance(detail_coverage, dict) and detail_coverage.get("complete") is True
                           and detail_coverage.get("after_sequence") == 0
                           and detail_coverage.get("through_sequence") == identity["sequence"]
                           and not detail_coverage.get("filter"))
    history_status = ("observed" if history_layer["operation_order"]["status"] == "observed"
                      or history_layer["operation_counts"]["status"] == "observed"
                      else "not_acquired")
    workflow_status = ("observed" if base_layer["processes"]["status"] == "observed"
                       or base_layer["catalog"]["status"] == "observed" else "not_acquired")
    issues = {"position_offsets":deepcopy(derived_positions),
              "orientation_offsets":deepcopy(derived_yaw),
              "repeated_failures":deepcopy(repeated_failures),
              "latest_rejection":deepcopy(latest_rejection),
              "idle_duration_s":idle_duration,
              "speech_target":deepcopy(target),
              "speech_operation_relation":deepcopy(conflicts)}
    understanding = {"current_state":{"status":"observed" if base_layer["state"]["status"] == "observed" else base_layer["state"]["status"],
                                       "parts":deepcopy(state_parts),"selected_part":selected_part,
                                       "observed_at_s":now},
                     "operation_history":{"status":history_status,
                                          "order":deepcopy(operation_order),"counts":deepcopy(operation_counts),
                                          "detail_events":events,"detail_complete":detail_complete,
                                          "detail_coverage":deepcopy(detail_coverage)},
                     "workflow":{"status":workflow_status,
                                 "processes":deepcopy(base_processes),"catalog":deepcopy(base_catalog),
                                 "order_check":deepcopy(order_check)},
                     "future_work":deepcopy(situation_layer.get("forecast", {"status":"not_acquired"})),
                     "issues":issues,
                     "issue_detection_status":"observed" if history_status == "observed"
                     or situation.get("failures") is not None or situation.get("speech") is not None
                     else "not_assessable",
                     "support_outcome":deepcopy(support_outcome)}
    missing=[]
    if detail.get("events") is None:
        missing.append("detail_events")
    if fact and fact.get("count") and fact.get("part"):
        explicit_counts=(operation_counts.get("grabs_by_part", {})
                         if counts_complete and isinstance(operation_counts,dict) else {})
        detail_grabs=sum(1 for row in events if row.get("part_id")==fact["part"] and row.get("action") in ("grab","grasp"))
        if fact["part"] in explicit_counts:
            fact["grabs"] = explicit_counts[fact["part"]]
            fact["detail_available"] = True
        elif (detail.get("events") is not None and isinstance(detail_coverage,dict)
              and detail_coverage.get("complete") is True
              and detail_coverage.get("after_sequence") == 0
              and detail_coverage.get("through_sequence") == identity["sequence"]
              and isinstance(detail_query,dict)
              and detail_query.get("event_type") == "operation"
              and detail_query.get("part_id") == fact["part"]):
            fact["grabs"] = detail_grabs
            fact["detail_available"] = True
            fact["evidence"] = list(dict.fromkeys(fact["evidence"]+[row.get("event_id") for row in events
                if row.get("part_id")==fact["part"] and row.get("action") in ("grab","grasp") and row.get("event_id")]))
        else:
            fact["detail_available"] = False
            missing.append("complete_operation_count_for_target")
    if fact and fact.get("past_operation_question") and fact.get("part"):
        matching = [row for row in events if row.get("part_id") == fact["part"]
                    and row.get("event_type") == "operation"
                    and type(row.get("sequence")) is int
                    and row["sequence"] <= identity["sequence"]]
        if matching:
            latest_operation = max(matching, key=lambda row: row["sequence"])
            fact["past_operation"] = deepcopy(latest_operation)
            fact["detail_available"] = True
            fact["evidence"] = list(dict.fromkeys(fact["evidence"] +
                                                  ([latest_operation["event_id"]]
                                                   if latest_operation.get("event_id") else [])))
        else:
            fact["detail_available"] = False
            missing.append("complete_past_operation_history_for_target")
    support = _support_candidate(fact, derived, target, missing)
    if (fact and fact.get("kind") == "rejected" and work_requirements
            and work_requirements.get("status") != "ready"):
        requirement_evidence=[]
        reference=work_requirements.get("definition_ref")
        if isinstance(reference,dict) and reference.get("definition_id") and reference.get("version"):
            requirement_evidence.append(
                f"assembly-definition:{reference['definition_id']}@{reference['version']}")
        requirement_evidence.extend(work_requirements.get("tool_readiness",{}).get("evidence_ids",[]))
        support={"status":"needs_more_information",
                 "text":"\u5de5\u7a0b\u3068\u5fc5\u8981\u5de5\u5177\u306e\u72b6\u614b\u3092\u78ba\u8a8d\u3059\u308b\u307e\u3067\u3001\u4f4d\u7f6e\u30fb\u59ff\u52e2\u306e\u6848\u5185\u3092\u4fdd\u7559\u3057\u307e\u3059\u3002",
                 "evidence_ids":list(dict.fromkeys([*fact.get("evidence",[]),*requirement_evidence])),
                 "specificity_level":0,"claim_type":"workflow_requirements_not_ready",
                 "workflow_requirements":deepcopy(work_requirements)}
    if (support.get("status") != "candidate" and conflicts
            and conflicts["status"] == "conflict" and fact and fact.get("kind") == "question"):
        support = {"status":"needs_more_information",
                   "text":"発話対象と操作対象が異なります。どちらについての質問か確認してください。",
                   "evidence_ids":conflicts["evidence_ids"],"specificity_level":0,
                   "claim_type":"observed_target_conflict"}
    detail_request = None
    if fact and fact.get("count") and fact.get("part") and not fact.get("detail_available"):
        detail_request = {"fields":["events"],"query":{"event_type":"operation","part_id":fact["part"],
                          "after_sequence":0,"at_or_before_sequence":identity["sequence"],
                          "fields":["event_id","event_type","part_id","action","sequence","time_s"]}}
    elif fact and fact.get("past_operation_question") and fact.get("part") and not fact.get("detail_available"):
        detail_request = {"fields":["events"],"query":{"event_type":"operation","part_id":fact["part"],
                          "after_sequence":0,"at_or_before_sequence":identity["sequence"],
                          "fields":["event_id","event_type","part_id","action","sequence","time_s"]}}
    support_triggered = bool(isinstance(latest, dict) and (
        latest.get("action") in ("attachment_rejected", "attach_rejected", "speech_transcript")
        or latest.get("event_type") in ("attachment_rejected", "attach_rejected", "speech_transcript")))
    if (isinstance(fact, dict) and fact.get("kind") == "interval"):
        support_triggered = True
    support_decision = ("candidate" if support.get("status") == "candidate" else
                        "clarification_required" if support.get("status") == "needs_more_information" and support_triggered else
                        "not_needed" if not support_triggered and not derived_positions and not derived_yaw else
                        "needs_review")
    if not support_triggered and not fact and not derived_positions and not derived_yaw:
        support = {"status":"not_needed","text":None,"evidence_ids":[],"specificity_level":None}
        support_decision = "not_needed"
    return {"schema":"scene-token-interpretation/1","session_id":identity["session_id"],
            "sequence":identity["sequence"],"observed":observed,"requirements":requirements,
            "derived":derived,"fact":fact,"inferred_speech_target":target,
            "understanding":understanding,"support_decision":support_decision,
            "missing_information":sorted(set(missing)),"detail_request":detail_request,
            "support_candidate":support,"support_triggered":support_triggered,
            "approval_required":True}


def _support_candidate(fact, derived, target, missing):
    if fact and fact.get("kind") == "interval":
        return {"status":"candidate","text":"一定時間、作業イベントがありません。手助けが必要ですか？",
                "evidence_ids":fact.get("evidence",[]),"specificity_level":2,
                "claim_type":"measured_inactivity; cause_unconfirmed"}
    if fact and fact.get("kind")=="question" and fact.get("count"):
        if fact.get("part") and fact.get("detail_available") and fact.get("grabs") is not None:
            return {"status":"candidate","text":f"{fact['part']}の把持記録は{fact['grabs']}回です。",
                    "evidence_ids":fact.get("evidence",[]),"specificity_level":2,
                    "claim_type":"observed_count"}
        return {"status":"needs_more_information","text":"対象部品の把持履歴を取得できません。熟練者に確認してください。",
                "evidence_ids":fact.get("evidence",[]),"specificity_level":0}
    if fact and fact.get("kind")=="question" and fact.get("past_operation_question"):
        past = fact.get("past_operation")
        if past and fact.get("detail_available"):
            return {"status":"candidate","text":f"{fact['part']}の操作履歴にsequence {past['sequence']}の{past.get('action', '操作')}が記録されています。",
                    "evidence_ids":fact.get("evidence",[]),"specificity_level":2,
                    "claim_type":"observed_historical_operation"}
        return {"status":"needs_more_information","text":"対象操作の完全な履歴を取得できません。熟練者に確認してください。",
                "evidence_ids":fact.get("evidence",[]),"specificity_level":0}
    if fact and fact.get("kind")=="question" and fact.get("related_failure") and fact.get("part"):
        failure=fact["related_failure"]
        evidence=fact.get("evidence",[])+([failure.get("event_id")] if failure.get("event_id") else [])
        return {"status":"candidate","text":f"{fact['part']}の{failure.get('target_id') or '取付先'}への取付拒否が記録されています。向きと位置のどちらを確認しますか？",
                "evidence_ids":list(dict.fromkeys(evidence)),"specificity_level":2,
                "claim_type":"observed_rejection; cause_unconfirmed"}
    for part, relation in derived["position_relations"].items():
        if relation["status"]=="offset_detected":
            return {"status":"candidate","text":f"{part}の現在位置と目標位置に差があります。目標位置への移動案を確認してください。",
                    "part_id":part,"suggested_position_m":relation["required_position_m"],
                    "translation_to_target_m":relation["translation_to_target_m"],
                    "distance_to_target_m":relation["distance_to_target_m"],
                    "cause_status":"unconfirmed","evidence_ids":relation["evidence_ids"],
                    "specificity_level":4}
    for part, relation in derived["orientation_relations"].items():
        if relation["status"]=="offset_detected":
            return {"status":"candidate","text":f"{part}の姿勢と目標姿勢に差があります。目標姿勢への回転案を確認してください。",
                    "part_id":part,"suggested_yaw_deg":relation["required_yaw_deg"],
                    "rotation_to_target_deg":relation["rotation_to_target_deg"],
                    "cause_status":"unconfirmed","evidence_ids":relation["evidence_ids"],
                    "specificity_level":4}
    if derived["selection_check"]["status"] == "wrong_part":
        item=derived["selection_check"]
        return {"status":"candidate","text":f"{item['selected_part']}が選択されています。次に必要な部品は{item['required_part']}です。確認してください。",
                "part_id":item["selected_part"],"evidence_ids":item.get("evidence_ids",[]),
                "specificity_level":2,"claim_type":"observed_selection_vs_task_requirement"}
    if derived["operation_order_check"]["status"] == "mismatch":
        item=derived["operation_order_check"]
        return {"status":"candidate","text":"観測された操作順序が作業手順と一致しません。次の工程を確認してください。",
                "evidence_ids":item.get("evidence_ids",[]),"specificity_level":2,
                "claim_type":"observed_order_vs_task_requirement"}
    if derived["repeated_failures"]:
        item=derived["repeated_failures"][0]
        return {"status":"candidate","text":f"{item['part_id']}で{item['count']}回の失敗が記録されています。原因を一緒に確認しますか？",
                "part_id":item["part_id"],"evidence_ids":item["evidence_ids"],
                "specificity_level":2,"claim_type":"observed_repeated_failure; cause_unconfirmed"}
    if fact and fact.get("kind")=="rejected":
        return {"status":"candidate","text":f"{fact.get('part') or '対象部品'}の取付拒否を確認しました。位置や向きを確認しますか？",
                "evidence_ids":fact.get("evidence",[]),"specificity_level":2}
    if fact and fact.get("kind")=="question":
        if fact.get("part"):
            return {"status":"candidate","text":f"{fact['part']}について、確認したい点を教えてください。",
                    "evidence_ids":fact.get("evidence",[]),"specificity_level":1}
        return {"status":"needs_more_information","text":"発話対象を一意に特定できません。部品名を確認してください。",
                "evidence_ids":fact.get("evidence",[]),"specificity_level":0}
    return {"status":"needs_more_information","text":"共有情報だけでは支援対象を特定できません。熟練者に確認してください。",
            "evidence_ids":[],"specificity_level":0}


def answer_evaluation_question(token, query):
    """Project generic interpreted facts into a requested evaluation answer.

    Query semantics are supplied by the evaluator; labels and case identifiers
    are not read by the shared interpreter.
    """
    interpretation = interpret_scene_token(token)
    observed = interpretation["observed"]
    understanding = interpretation["understanding"]
    derived = interpretation["derived"]
    state = understanding["current_state"]
    history = understanding["operation_history"]
    kind = query["kind"]
    evidence = []
    result = None
    if kind == "restore_pose":
        part = state["parts"].get(query["part_id"])
        if part is not None:
            result = {"status":"pose_restored","part_id":query["part_id"],**part}
    elif kind == "wrong_selection":
        selected = state.get("selected_part") or observed["state"].get("selected_part")
        required = query["required_part"]
        if selected is not None:
            result = {"status":"wrong_part_selected" if selected != required else "required_part_selected",
                      "selected_part":selected,"required_part":required}
    elif kind == "position_error":
        row = derived["position_relations"].get(query["part_id"])
        if row:
            aligned = row["distance_to_target_m"] <= query["tolerance_m"]
            result = {"status":"position_aligned" if aligned else "position_misaligned",
                      "part_id":query["part_id"]}
            if not aligned:
                result["suggested_position_m"] = row["required_position_m"]
            evidence = row["evidence_ids"]
    elif kind == "orientation_error":
        row = derived["orientation_relations"].get(query["part_id"])
        if row:
            aligned = abs(row["rotation_to_target_deg"]) <= query["tolerance_deg"]
            result = {"status":"orientation_aligned" if aligned else "orientation_misaligned",
                      "part_id":query["part_id"]}
            if not aligned:
                result["suggested_yaw_deg"] = row["required_yaw_deg"]
            evidence = row["evidence_ids"]
    elif kind == "order_check":
        order = derived["operation_order_check"]["observed_order"]
        if order is not None:
            result = {"status":"order_mismatch" if order != query["expected_order"] else "order_matches",
                      "observed_order":order}
            evidence = derived["operation_order_check"]["evidence_ids"]
    elif kind == "failure_count":
        row = next((item for item in derived["repeated_failures"]
                    if item["part_id"] == query["part_id"]), None)
        count = row["count"] if row else history["counts"].get("failure_counts", {}).get(query["part_id"])
        if count is not None:
            result = {"status":"repeated_failure" if count >= query["repeat_threshold"] else "failure_below_threshold",
                      "part_id":query["part_id"],"count":count}
            evidence = row["evidence_ids"] if row else history["counts"].get("evidence_ids", [])
    elif kind == "stall_check":
        duration = derived["idle_duration_s"]
        if duration is not None:
            result = {"status":"stalled" if duration >= query["threshold_s"] else "active",
                      "duration_s":duration}
            event = observed.get("latest_event") or {}
            evidence = [event.get("event_id")] if event.get("event_id") else []
    elif kind == "speech_target":
        target = interpretation["inferred_speech_target"]
        if target.get("status") == "inferred":
            result = {"status":"speech_target","part_id":target["part_id"]}
            evidence = target.get("evidence_ids", [])
    elif kind == "speech_target_conflict":
        conflict = derived["speech_target_relation"]
        if conflict and conflict["status"] == "conflict":
            result = {"status":"target_conflict","speech_target":conflict["speech_target"],
                      "operation_target":conflict["operation_target"]}
            evidence = conflict["evidence_ids"]
    elif kind == "past_operation":
        matches = [event for event in history["detail_events"]
                   if event.get("part_id") == query["part_id"]
                   and event.get("action") == query["action"]
                   and event.get("sequence", query["at_or_before_sequence"] + 1)
                   <= query["at_or_before_sequence"]]
        if matches:
            event = max(matches, key=lambda row:row.get("sequence", -1))
            result = {"status":"past_operation_found","part_id":event["part_id"],
                      "action":event["action"],"sequence":event["sequence"]}
            evidence = [event["event_id"]] if event.get("event_id") else []
    elif kind == "support_result":
        support = derived["support_outcome"]
        part = support.get("target_part") if support.get("support_id") == query["support_id"] else None
        attached = state["parts"].get(part, {}).get("attached") if part else None
        if support.get("status") == "applied" and attached is True:
            result = {"status":"support_applied","support_id":query["support_id"],"part_id":part}
            evidence = support.get("evidence_ids", [])
    if result is None:
        return {"result":None,"level":0,"evidence":evidence,
                "abstention_reason":"insufficient_or_ambiguous_observed_information"}
    levels = {"restore_pose":1,"wrong_selection":2,"position_error":4,"orientation_error":4,
              "order_check":3,"failure_count":3,"stall_check":3,"speech_target":1,
              "speech_target_conflict":2,"past_operation":2,"support_result":2}
    return {"result":result,"level":levels[kind],"evidence":sorted(item for item in evidence if item)}
