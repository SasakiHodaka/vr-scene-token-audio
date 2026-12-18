"""Adapters to a common four-layer Scene Token view without replacing source wires."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import argparse
import os
import tempfile
import math


SCHEMA = "scene-token-integrated/1"
STATUSES = {"observed", "not_acquired", "not_applicable", "unknown", "retrieval_failed"}


def tagged(value=None, status="observed"):
    if status not in STATUSES:
        raise ValueError("unsupported information status")
    if status == "observed":
        if value is None:
            raise ValueError("observed fields require a non-null value")
        return {"status": status, "value": deepcopy(value)}
    if value is not None:
        raise ValueError("unavailable fields cannot carry a value")
    return {"status": status}


def _source_field(source, key, *, missing="not_acquired"):
    if key not in source:
        return tagged(status=missing)
    value = source[key]
    return tagged(value) if value is not None else tagged(status="unknown")


def _identity(source_schema, source_id, session_id, clock_id, frame, sequence, observed_at_s):
    stable = json.dumps([source_schema, source_id, session_id, sequence],
                        separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return {"token_id": sha256(stable).hexdigest(), "session_id": session_id,
            "clock_id": tagged(clock_id) if clock_id else tagged(status="not_acquired"),
            "coordinate_frame": tagged(frame) if frame else tagged(status="not_acquired"),
            "sequence": sequence, "observed_at_s": observed_at_s,
            "generated_at_utc": tagged(status="not_acquired"),
            "source_schema": source_schema, "source_id": source_id}


def _operation_summary(events):
    order = {}
    counts = {}
    for row in events:
        kind = row.get("kind", "")
        action = row.get("action", "")
        if kind not in ("operation", "attachment_rejected") and action not in (
                "grab", "move", "rotate", "attach", "detach", "release", "attachment_rejected"):
            continue
        part = row.get("object_id") or row.get("part")
        if not part:
            continue
        counts[part] = counts.get(part, 0) + 1
        target = row.get("target_id")
        if target:
            value = order.setdefault(part, {"targets": [], "evidence_ids": []})
            value["targets"].append(target)
            if row.get("event_id"):
                value["evidence_ids"].append(row["event_id"])
    return order, counts


def _situations(events):
    failures, speech, stalls, support = [], [], [], []
    for row in events:
        kind = str(row.get("kind", "")).lower()
        action = str(row.get("action", "")).lower()
        if "reject" in kind or "reject" in action or "fail" in kind or "fail" in action:
            failures.append(deepcopy(row))
        if "speech" in kind or "utterance" in kind or "transcript" in kind:
            speech.append(deepcopy(row))
        if "stall" in kind or "pause" in kind:
            stalls.append(deepcopy(row))
        if "support" in kind or "guidance" in kind:
            support.append(deepcopy(row))
    return failures, stalls, speech, support


def validate_integrated(token):
    if not isinstance(token, dict) or token.get("schema") != SCHEMA:
        raise ValueError("unsupported integrated Scene Token")
    if set(token) != {"schema", "identity", "layers", "transport", "extensions"}:
        raise ValueError("invalid integrated Scene Token envelope fields")
    identity = token.get("identity")
    layers = token.get("layers")
    transport = token.get("transport")
    if not isinstance(identity, dict) or not isinstance(layers, dict) or not isinstance(transport, dict):
        raise ValueError("integrated token is missing a required envelope")
    if (not isinstance(identity.get("token_id"), str) or len(identity["token_id"]) != 64
            or any(ch not in "0123456789abcdef" for ch in identity["token_id"])
            or not identity.get("session_id") or type(identity.get("sequence")) is not int
            or type(identity.get("observed_at_s")) not in (int, float)
            or not math.isfinite(identity["observed_at_s"]) or identity["observed_at_s"] < 0
            or identity["sequence"] < 0 or not identity.get("source_schema")
            or not identity.get("source_id")):
        raise ValueError("invalid integrated token identity")
    allowed_identity = {"token_id", "session_id", "clock_id", "coordinate_frame", "sequence",
                        "observed_at_s", "generated_at_utc", "source_schema", "source_id",
                        "source_update_sequence"}
    if set(identity) - allowed_identity:
        raise ValueError("unknown integrated identity fields")
    for field in ("clock_id", "coordinate_frame", "generated_at_utc"):
        _validate_tagged(identity.get(field))
    if "source_update_sequence" in identity:
        _validate_tagged(identity["source_update_sequence"])
    for layer_name, fields in (("base", ("state", "processes", "catalog")),
                               ("history_summary", ("operation_order", "operation_order_scope",
                                                    "operation_counts", "latest_event")),
                               ("situation_dependent", ("failures", "stalls", "speech", "support",
                                                         "relations")),
                               ("on_demand_detail", ("events", "evidence", "references"))):
        layer = layers.get(layer_name)
        if not isinstance(layer, dict):
            raise ValueError(f"missing layer {layer_name}")
        for field in fields:
            _validate_tagged(layer.get(field))
        allowed = set(fields)
        if layer_name == "base":
            allowed.add("checkpoint_state")
        elif layer_name == "history_summary":
            allowed.update(("previous_event_id", "checkpoint_tail"))
        elif layer_name == "situation_dependent":
            allowed.add("forecast")
        elif layer_name == "on_demand_detail":
            allowed.update(("latest_event", "evidence_refs"))
        if set(layer) - allowed:
            raise ValueError(f"unknown fields in layer {layer_name}")
        for key in set(layer) & allowed - set(fields):
            _validate_tagged(layer[key])
    if set(layers) != {"base", "history_summary", "situation_dependent", "on_demand_detail"}:
        raise ValueError("unknown integrated information layer")
    if transport.get("mode") not in ("snapshot", "source_update", "delta", "checkpoint"):
        raise ValueError("invalid transport mode")
    for field in ("source_version", "update_sequence", "checkpoint_id", "checkpoint_sequence",
                  "based_on_token_id", "observation_gap"):
        _validate_tagged(transport.get(field))
    if set(transport) != {"mode", "source_version", "update_sequence", "checkpoint_id",
                          "checkpoint_sequence", "based_on_token_id", "observation_gap"}:
        raise ValueError("unknown transport fields")
    if not isinstance(token.get("extensions"), dict):
        raise ValueError("extensions must be an object")
    return token


def _validate_tagged(value):
    if not isinstance(value, dict) or value.get("status") not in STATUSES:
        raise ValueError("invalid tagged information status")
    if value["status"] == "observed":
        if "value" not in value or value["value"] is None or set(value) != {"status", "value"}:
            raise ValueError("observed status requires exactly one non-null value")
    elif set(value) != {"status"}:
        raise ValueError("non-observed status cannot carry a value")


def from_collaboration(token):
    """Project scene-token-collaboration/1 into the four-layer common contract."""
    from scene_token_collaboration import SCHEMA as COLLAB_SCHEMA, validate

    validate(token)
    if token.get("schema") != COLLAB_SCHEMA:
        raise ValueError("unsupported collaboration source")
    meta = token["metadata"]
    events = deepcopy(token["events"])
    order, counts = _operation_summary(events)
    failures, stalls, speech, support = _situations(events)
    clock_id = meta.get("clock_id")
    frame = meta.get("coordinate_frame")
    # Evidence is carried in its canonical on-demand layer below. Duplicating
    # every full source observation in extensions made Unity snapshots roughly
    # twice as large without adding receiver-visible facts.
    source_metadata = {key: deepcopy(value) for key, value in meta.items() if key != "evidence"}
    identity = _identity(COLLAB_SCHEMA, meta.get("token_id", str(meta["index"])),
                         meta["session_id"], clock_id, frame, meta["last_sequence"], meta["at_s"])
    identity["source_update_sequence"] = _source_field(meta, "update_sequence")
    return validate_integrated({
        "schema": SCHEMA,
        "identity": identity,
        "layers": {
            "base": {"state": tagged(token["state"]),
                     "processes": tagged({
                         "observed_states": tagged(token["state"].get("processes", {})),
                         "derived_assembly_progress": tagged(status="not_acquired"),
                         "active_work_requirements": tagged(status="not_acquired"),
                     }),
                     "catalog": tagged({k: meta[k] for k in (
                         "effective_catalog_version", "effective_catalog_complete")})},
            "history_summary": {"operation_order": tagged(order),
                                "operation_order_scope": tagged("frame_events"),
                                "operation_counts": tagged(counts),
                                "latest_event": tagged(events[-1]) if events else tagged(status="not_applicable")},
            "situation_dependent": {"failures": tagged(failures), "stalls": tagged(stalls),
                                    "speech": tagged(speech), "support": tagged(support),
                                    "relations": tagged(token["relations"]),
                                    "forecast": tagged(status="not_acquired")},
            "on_demand_detail": {"events": tagged(events),
                                 "evidence": tagged(meta["evidence"]),
                                 "references": tagged(token["references"])},
        },
        "transport": {"mode": "source_update" if "update_sequence" in meta else "snapshot",
                      "source_version": _source_field(meta, "token_id"),
                      "update_sequence": _source_field(meta, "update_sequence"),
                      "checkpoint_id": tagged(status="not_acquired"),
                      "checkpoint_sequence": tagged(status="not_acquired"),
                      "based_on_token_id": tagged(status="not_acquired"),
                      "observation_gap": tagged(meta["observation_gap"])},
        "extensions": {"source_metadata": source_metadata,
                       "evidence_location": "layers.on_demand_detail.evidence"},
    })


def from_unity_packet(packet, frame_index):
    """Adapt a Unity observation packet via its existing validated collaboration adapter."""
    from scene_token_collaboration import export_frame
    if packet.get("schema") != "scene-token-unity-observations/1":
        raise ValueError("unsupported Unity observation packet")
    matches = [frame for frame in packet.get("tokens", []) if frame.get("index") == frame_index]
    if len(matches) != 1:
        raise ValueError("Unity frame index is missing or ambiguous")
    return from_collaboration(export_frame(packet, matches[0]))


def _work_requirement_tag(token):
    """Project current DAG/tool requirements without promoting them to observations."""
    progress = token.get("assembly_progress")
    if not isinstance(progress, dict) or progress.get("status") != "available":
        return tagged(status="not_acquired")
    processes = token.get("scene", {}).get("processes", [])
    active = [row for row in processes if isinstance(row, dict) and row.get("value") == "started"]
    phase = active[0].get("name") if len(active) == 1 else None
    definition_ref = token.get("assembly_definition_ref")
    progress_ref = {"definition_id":progress.get("definition_id"),
                    "version":progress.get("definition_version")}
    base = {"schema":"scene-token-work-requirements/1",
            "definition_ref":deepcopy(definition_ref),
            "is_observed_fact":False, "active_phase_observed":bool(phase),
            "active_phases":[row.get("name") for row in active if row.get("name")]}
    if (not isinstance(definition_ref, dict)
            or not isinstance(definition_ref.get("definition_id"), str)
            or not isinstance(definition_ref.get("version"), str)
            or not isinstance(progress_ref["definition_id"], str)
            or not isinstance(progress_ref["version"], str)):
        return tagged({**base,"status":"workflow_state_unavailable","phase":phase,
                       "part":None,"mount":None,"required_tool_ids":[],
                       "missing_prerequisite_ids":[],"progress_definition_ref":progress_ref,
                       "tool_readiness":{"status":"unknown","unknown_tool_ids":[],
                           "unavailable_tool_ids":[],"evidence_ids":[]}})
    if (definition_ref["definition_id"] != progress_ref["definition_id"]
            or definition_ref["version"] != progress_ref["version"]):
        return tagged({**base,"status":"definition_mismatch","phase":phase,
                       "part":None,"mount":None,"required_tool_ids":[],
                       "missing_prerequisite_ids":[],"progress_definition_ref":progress_ref,
                       "tool_readiness":{"status":"unknown","unknown_tool_ids":[],
                           "unavailable_tool_ids":[],"evidence_ids":[]}})
    if not phase:
        return tagged({**base,"status":"active_phase_unavailable","phase":None,
                       "part":None,"mount":None,
                       "required_tool_ids":[],"missing_prerequisite_ids":[],
                       "tool_readiness":{"status":"unknown","unknown_tool_ids":[],
                           "unavailable_tool_ids":[],"evidence_ids":[]}})
    ready = next((row for row in progress.get("ready_steps", []) if row.get("phase") == phase), None)
    blocked = next((row for row in progress.get("blocked_steps", []) if row.get("phase") == phase), None)
    tool_block = next((row for row in progress.get("tool_blocked_steps", [])
                       if row.get("phase") == phase), None)
    row = ready or tool_block or blocked or {}
    missing_prerequisites = list(row.get("missing_prerequisites", []))
    unknown_tools = list((tool_block or {}).get("unknown_tools", []))
    unavailable_tools = list((tool_block or {}).get("missing_tools", []))
    evidence_ids = list((ready or {}).get("tool_evidence_ids", [])
                        or (tool_block or {}).get("evidence_ids", []))
    if missing_prerequisites:
        status, tool_status = "prerequisites_blocked", "not_assessed_until_phase_ready"
    elif unknown_tools:
        status, tool_status = "tool_state_unknown", "unknown"
    elif unavailable_tools:
        status, tool_status = "tool_unavailable", "unavailable"
    elif ready:
        status = "ready"
        tool_status = "ready" if row.get("required_tools") else "not_required"
    else:
        status, tool_status = "workflow_state_unavailable", "unknown"
    return tagged({**base,"status":status,"phase":phase,"part":row.get("part"),
                   "mount":row.get("mount"),
                   "required_tool_ids":list(row.get("required_tools", [])),
                   "missing_prerequisite_ids":missing_prerequisites,
                   "tool_readiness":{"status":tool_status,
                       "unknown_tool_ids":unknown_tools,
                       "unavailable_tool_ids":unavailable_tools,
                       "evidence_ids":evidence_ids}})


def _forecast_projection(token):
    """Keep future candidates in the situation layer, separate from observed facts."""
    source = token.get("forecast")
    sequence = token.get("sequence")
    if isinstance(source, dict) and source.get("schema") == "scene-token-forecast/1":
        if source.get("as_of_sequence") == sequence:
            behavioral = tagged(deepcopy(source))
        elif source.get("status") == "insufficient_history" and not source.get("predictions"):
            # Preserve the explicit reason for abstention while refusing to reuse
            # any stale behavioral prediction as if it described the current state.
            behavioral = tagged({"status":"insufficient_history",
                                 "source_as_of_sequence":source.get("as_of_sequence"),
                                 "current_sequence":sequence,
                                 "predictions":[]})
        else:
            behavioral = tagged(status="unknown")
    elif source is None:
        behavioral = tagged(status="not_acquired")
    else:
        behavioral = tagged(status="unknown")
    preview = token.get("workflow_preview")
    if isinstance(preview, dict):
        embedded = preview.get("future_work")
        embedded_as_of = embedded.get("as_of") if isinstance(embedded, dict) else None
        embedded_is_stale = (isinstance(embedded_as_of, dict)
            and ((embedded_as_of.get("sequence") is not None
                  and embedded_as_of.get("sequence") != sequence)
                 or (embedded_as_of.get("token_version") is not None
                     and embedded_as_of.get("token_version") != token.get("version"))))
        if embedded_is_stale:
            workflow = tagged(status="unknown")
        else:
            workflow = tagged({"as_of":{"token_version":token.get("version"),
                                         "sequence":sequence,"at_s":token.get("at_s")},
                               "freshness":{"expires_on_version_change":True,
                                            "expires_on_sequence_change":True,
                                            "requires_recompute_on_update":True,
                                            "invalidated_by":["relevant_process_state_change",
                                                              "definition_identity_change",
                                                              "observation_gap"]},
                               "value":deepcopy(preview)})
    else:
        workflow = tagged(status="not_acquired")
    if behavioral["status"] != "observed" and workflow["status"] != "observed":
        return tagged(status="not_acquired")
    return tagged({"schema":"scene-token-situation-forecast/1",
                   "is_observed_fact":False,
                   "behavioral_prediction":behavioral,
                   "definition_derived_work":workflow})


def from_pc_support(token):
    """Adapt a pc-support/1 full snapshot; absent historical data remains unavailable."""
    if not isinstance(token, dict) or token.get("schema") != "pc-support/1":
        raise ValueError("unsupported PC support source")
    for key in ("session_id", "sequence", "at_s", "version"):
        if key not in token:
            raise ValueError(f"PC support source lacks {key}")
    f2 = token.get("f2") if isinstance(token.get("f2"), dict) else {}
    event = token.get("event") if isinstance(token.get("event"), dict) else None
    events = [deepcopy(event)] if event else []
    identity = _identity("pc-support/1", token["version"], token["session_id"],
                         token.get("clock_id"), token.get("coordinate_frame"),
                         token["sequence"], token["at_s"])
    speech_context = f2.get("speech_context")
    speech_summary = f2.get("speech_summary")
    roots = sorted({eid for row in f2.get("target_order", {}).values()
                    if isinstance(row, dict) for eid in row.get("evidence_ids", [])})
    forecast_source = token.get("forecast")
    if isinstance(forecast_source, dict) and isinstance(forecast_source.get("predictions"), list):
        roots = sorted(set(roots) | {eid for row in forecast_source["predictions"]
                                     if isinstance(row, dict)
                                     for eid in row.get("evidence_ids", [])
                                     if isinstance(eid, str) and eid})
    order = f2.get("target_order")
    order_scope = f2.get("target_order_scope", "session_spine")
    operation_counts = f2.get("operation_counts")
    counts_complete = (isinstance(operation_counts, dict)
                       and isinstance(operation_counts.get("coverage"), dict)
                       and operation_counts["coverage"].get("complete") is True)
    held = speech_context.get("held_parts", {}) if isinstance(speech_context, dict) else {}
    rejections = speech_context.get("recent_rejections", []) if isinstance(speech_context, dict) else []
    situation = {"failures": rejections,
                 "speech": token.get("speech"),
                 "speech_context": speech_context,
                 "speech_summary": speech_summary,
                 "held_parts": held}
    source_scene = token.get("scene")
    if isinstance(source_scene, dict):
        # Keep only current state in layer 1. The source scene's rolling event
        # list belongs to history/situation/detail and must not leak into B.
        base_scene = {key: deepcopy(source_scene[key]) for key in
                      ("points", "processes", "time", "gap", "withheld") if key in source_scene}
        scene_field = tagged(base_scene)
    else:
        scene_field = _source_field(token, "scene")
    state = {"scene": scene_field,
             "attachments": _source_field(token, "attachments"),
             "rotation": _source_field(token, "rotation")}
    observed_processes = (tagged(deepcopy(source_scene["processes"]))
                         if isinstance(source_scene, dict) and "processes" in source_scene
                         else tagged(status="not_acquired"))
    derived_progress = (_source_field(token, "assembly_progress")
                        if isinstance(token.get("assembly_progress"), dict)
                        else tagged(status="not_acquired"))
    process_state = {"observed_states": observed_processes,
                     "derived_assembly_progress": derived_progress,
                     "active_work_requirements": _work_requirement_tag(token)}
    catalog = ({"assembly_definition_ref":tagged(token["assembly_definition_ref"])}
               if isinstance(token.get("assembly_definition_ref"), dict) else None)
    return validate_integrated({
        "schema": SCHEMA,
        "identity": identity,
        "layers": {
            "base": {"state": tagged(state),
                     "processes": tagged(process_state),
                     "catalog": tagged(catalog) if catalog else tagged(status="not_acquired")},
            "history_summary": {"operation_order": tagged(order) if order is not None
                                else tagged(status="not_acquired"),
                                "operation_order_scope": tagged(order_scope) if order is not None
                                else tagged(status="not_acquired"),
                                "operation_counts": tagged(operation_counts) if counts_complete
                                else tagged(status="not_acquired"),
                                "latest_event": tagged(event) if event else tagged(status="not_applicable"),
                                "previous_event_id": _source_field(token, "previous")},
            "situation_dependent": {"failures": tagged(rejections),
                                    "stalls": tagged(token.get("interval")) if "interval" in token
                                    else tagged(status="not_acquired"),
                                    "speech": tagged(situation),
                                    "support": tagged(status="not_acquired"),
                                    "relations": tagged(status="not_acquired"),
                                    "forecast": _forecast_projection(token)},
            "on_demand_detail": {"events": tagged(status="not_acquired"),
                                 "latest_event": tagged(event) if event else tagged(status="not_applicable"),
                                 "evidence": tagged(status="not_acquired"),
                                 "evidence_refs": tagged(roots) if roots else tagged(status="not_acquired"),
                                 "references": tagged(status="not_acquired")},
        },
        "transport": {"mode": "snapshot", "source_version": tagged(token["version"]),
                      "update_sequence": tagged(token["sequence"]),
                      "checkpoint_id": tagged(status="not_acquired"),
                      "checkpoint_sequence": tagged(status="not_acquired"),
                      "based_on_token_id": tagged(status="not_acquired"),
                      "observation_gap": (tagged(False) if token.get("valid") is True
                                          else tagged(status="unknown"))},
        "extensions": {"source_f2_schema": f2.get("schema"),
                       "source_f2_version": f2.get("version"),
                       "source_valid": _source_field(token, "valid"),
                       **({"assembly_definition_ref":tagged(token["assembly_definition_ref"])}
                          if token.get("assembly_definition_ref") else {})},
    })


def apply_checkpoint_view(token, checkpoint):
    """Attach a validated long-session checkpoint to an integrated token view."""
    validate_integrated(token)
    if checkpoint.get("schema") != "scene-token-checkpoint/2":
        raise ValueError("unsupported checkpoint schema")
    if checkpoint.get("session_id") != token["identity"]["session_id"]:
        raise ValueError("checkpoint belongs to another session")
    sequence = checkpoint.get("applied_sequence")
    state = checkpoint.get("current_state")
    counts = checkpoint.get("operation_counts")
    tail = checkpoint.get("order_tail")
    if (type(sequence) is not int or sequence < 0 or not isinstance(state, dict)
            or (counts is not None and not isinstance(counts, dict)) or not isinstance(tail, list)):
        raise ValueError("invalid checkpoint fields")
    tail_sequences = [row.get("sequence") for row in tail if isinstance(row, dict)]
    if len(tail_sequences) != len(tail) or (tail and tail_sequences != list(
            range(sequence - len(tail) + 1, sequence + 1))):
        raise ValueError("checkpoint tail is not contiguous or does not end at applied_sequence")
    result = deepcopy(token)
    prior_seq = result["transport"].get("checkpoint_sequence", {})
    if prior_seq.get("status") == "observed" and sequence < prior_seq["value"]:
        raise ValueError("checkpoint would rewind integrated history")
    packed = json.dumps(checkpoint, ensure_ascii=False, sort_keys=True,
                        separators=(",", ":"), allow_nan=False).encode("utf-8")
    checkpoint_id = sha256(packed).hexdigest()
    result["layers"]["base"]["checkpoint_state"] = tagged(state)
    result["layers"]["history_summary"]["checkpoint_tail"] = tagged(tail)
    result["layers"]["history_summary"]["operation_order_scope"] = tagged("checkpoint_tail")
    result["layers"]["history_summary"]["operation_counts"] = (
        tagged(counts) if counts is not None else tagged(status="not_acquired"))
    result["transport"].update(mode="checkpoint", checkpoint_id=tagged(checkpoint_id),
                               checkpoint_sequence=tagged(sequence),
                               based_on_token_id=tagged(result["identity"]["token_id"]))
    return validate_integrated(result)


def canonical_json(token):
    validate_integrated(token)
    return json.dumps(token, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def restore_integrated_view(token):
    """Restore the receiver-facing view without treating estimates as observations.

    This intentionally returns tagged fields instead of inventing missing values.
    It is a semantic projection for PC receivers, not a Unity transform adapter.
    """
    validate_integrated(token)
    layers = token["layers"]
    state_tag = layers["base"]["state"]
    state = state_tag.get("value") if state_tag["status"] == "observed" else None
    process_state = layers["base"]["processes"]
    process_value = process_state.get("value", {}) if process_state["status"] == "observed" else {}
    work_requirements = (deepcopy(process_value.get("active_work_requirements", tagged(status="not_acquired")))
                         if isinstance(process_value, dict) else tagged(status="not_acquired"))
    result = {
        "session_id": token["identity"]["session_id"],
        "sequence": token["identity"]["sequence"],
        "observed_at_s": token["identity"]["observed_at_s"],
        "state": tagged(state) if state is not None else tagged(status=state_tag["status"]),
        "processes": deepcopy(layers["base"]["processes"]),
        "work_requirements": work_requirements,
        "catalog": deepcopy(layers["base"]["catalog"]),
        "operation_order": deepcopy(layers["history_summary"]["operation_order"]),
        "operation_order_scope": deepcopy(layers["history_summary"]["operation_order_scope"]),
        "operation_counts": deepcopy(layers["history_summary"]["operation_counts"]),
        "failures": deepcopy(layers["situation_dependent"]["failures"]),
        "speech": deepcopy(layers["situation_dependent"]["speech"]),
        "support": deepcopy(layers["situation_dependent"]["support"]),
        "forecast": deepcopy(layers["situation_dependent"].get(
            "forecast", tagged(status="not_acquired"))),
        "events": deepcopy(layers["on_demand_detail"]["events"]),
        "evidence": deepcopy(layers["on_demand_detail"]["evidence"]),
        "transport": deepcopy(token["transport"]),
    }
    return result


def interpret_integrated(token):
    """Derive support facts from the integrated token only.

    This function has no source snapshot, event archive, or answer-label input.
    It returns an inference as a separate field and preserves evidence IDs.
    """
    from pc_live_context import resolve_speech_target

    validate_integrated(token)
    layers = token["layers"]
    identity = token["identity"]
    latest_tag = layers["history_summary"]["latest_event"]
    latest = latest_tag.get("value") if latest_tag["status"] == "observed" else None
    situation_tag = layers["situation_dependent"]["speech"]
    situation = situation_tag.get("value", {}) if situation_tag["status"] == "observed" else {}
    context = situation.get("speech_context", {}) if isinstance(situation, dict) else {}
    summary = situation.get("speech_summary", {}) if isinstance(situation, dict) else {}
    if not isinstance(context, dict):
        context = {}
    if not isinstance(summary, dict):
        summary = {}
    speech_rows = situation.get("speech", {}) if isinstance(situation, dict) else {}
    utterance = None
    speech_event_id = latest.get("event_id") if isinstance(latest, dict) else None
    if isinstance(speech_rows, dict):
        for row in speech_rows.values():
            if (isinstance(row, list) and len(row) >= 2 and row[1] == speech_event_id
                    and isinstance(row[0], dict) and isinstance(row[0].get("text"), str)):
                utterance = row[0]["text"]
                break

    failure_tag = layers["situation_dependent"]["failures"]
    failures = failure_tag.get("value", []) if failure_tag["status"] == "observed" else []
    if not isinstance(failures, list):
        failures = []
    fact = None
    inferred_target = {"status": "not_applicable"}
    if (isinstance(latest, dict) and latest.get("action") == "speech_transcript"
            and latest.get("actor_id", "learner") == "learner" and utterance is not None):
        resolution = resolve_speech_target(utterance, {**context, "summary": summary},
                                           identity["observed_at_s"])
        inferred_target = ({"status": "inferred", "value": resolution,
                            "evidence_ids": list(resolution["evidence_ids"])}
                           if resolution else {"status": "abstained", "value": None,
                                               "reason": "no_unambiguous_observed_target"})
        evidence = [speech_event_id] if speech_event_id else []
        if resolution:
            evidence.extend(resolution["evidence_ids"])
            related_failure = next((row for row in reversed(failures)
                                    if isinstance(row, dict) and row.get("part") == resolution["part"]
                                    and type(row.get("at_s")) in (int, float)
                                    and 0 <= identity["observed_at_s"] - row["at_s"] <= 5.0), None)
            if related_failure and related_failure.get("event_id"):
                evidence.append(related_failure["event_id"])
        else:
            related_failure = None
        text = utterance
        fact = {"kind": "question", "text": text,
                "part": resolution["part"] if resolution else None,
                "target_basis": resolution["basis"] if resolution else "unresolved",
                "count": "何回" in text and ("つか" in text or "把持" in text),
                "evidence": list(dict.fromkeys(evidence)),
                "related_failure": deepcopy(related_failure),
                "input_basis": "integrated-token",
                "detail_available": layers["on_demand_detail"]["events"]["status"] == "observed"}
    elif failures:
        failure = failures[-1]
        failure_id = failure.get("event_id") if isinstance(failure, dict) else None
        if (isinstance(failure, dict) and isinstance(latest, dict)
                and latest.get("event_id") == failure_id and failure.get("part")):
            coexisting = [dict(row, status="observed",
                               priority=("current_trigger" if row.get("event_id") == failure_id
                                         else "coexisting"))
                          for row in failures if isinstance(row, dict) and row.get("event_id")]
            fact = {"kind": "rejected", "part": failure["part"],
                    "target_id": failure.get("target_id"),
                    "evidence": [failure_id] if failure_id else [],
                    "coexisting_failures": coexisting,
                    "input_basis": "integrated-token"}
            inferred_target = {"status": "not_applicable"}
    if fact is None and isinstance(latest, dict):
        stall_tag = layers["situation_dependent"]["stalls"]
        previous_tag = layers["history_summary"].get("previous_event_id", {})
        previous_id = previous_tag.get("value") if previous_tag.get("status") == "observed" else None
        seconds = stall_tag.get("value") if stall_tag.get("status") == "observed" else None
        if latest.get("action") == "interval_elapsed" and type(seconds) in (int, float) and seconds >= 10:
            fact = {"kind": "interval", "seconds": seconds,
                    "evidence": [value for value in (previous_id, latest.get("event_id")) if value],
                    "input_basis": "integrated-token"}

    state_tag = layers["base"]["state"]
    state = state_tag.get("value") if state_tag["status"] == "observed" else None
    scene_tag = state.get("scene", {}) if isinstance(state, dict) else {}
    scene = scene_tag.get("value") if isinstance(scene_tag, dict) and scene_tag.get("status") == "observed" else None
    parts = scene.get("points", []) if isinstance(scene, dict) else []
    observed = {
        "session_id": identity["session_id"],
        "sequence": identity["sequence"],
        "observed_at_s": identity["observed_at_s"],
        "latest_event": deepcopy(latest_tag),
        "failures": deepcopy(failure_tag),
        "speech_text": tagged(utterance) if utterance is not None else tagged(status="not_applicable"),
        "part_positions": tagged(parts) if scene is not None else tagged(status="not_acquired"),
        "operation_order": deepcopy(layers["history_summary"]["operation_order"]),
    }
    missing = []
    if layers["on_demand_detail"]["events"]["status"] != "observed":
        missing.append("detailed_event_history")
    if layers["on_demand_detail"]["evidence"]["status"] != "observed":
        missing.append("evidence_body")
    return {"observed": observed, "inferred_speech_target": inferred_target,
            "fact": fact, "missing_information": missing}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=("pc-support", "collaboration", "unity"))
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--frame-index", type=int)
    args = parser.parse_args()
    source = json.loads(args.input.read_text(encoding="utf-8"))
    if args.source == "pc-support":
        result = from_pc_support(source)
    elif args.source == "collaboration":
        result = from_collaboration(source)
    else:
        if args.frame_index is None:
            parser.error("--frame-index is required for Unity observation packets")
        result = from_unity_packet(source, args.frame_index)
    output = canonical_json(result)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".integrated-token-", dir=args.output.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(output + "\n")
        os.replace(temporary, args.output)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    print(f"{result['schema']} source={args.source} token={result['identity']['token_id']}")


if __name__ == "__main__":
    main()
