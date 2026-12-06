"""Exhaustive five-component ablation, separate from the frozen Q1–Q14 evaluations."""
from itertools import product
from hashlib import sha256
import json
from time import perf_counter_ns

from compare_live_judgment import answer as basic_answer
from scene_token_judgment import evaluate_payload, project
from unity_observation_pipeline import Receiver, deliver, encode, key

ELEMENTS = ("state", "events", "relations", "metadata", "references")
META = frozenset(("session", "interval", "time", "version", "sequence"))
# These are requirements of this evaluation contract, not empirical claims of universal necessity.
CONTRACT = {
    "Q1": ("SDK completion and observation ID", {"session", "interval"}, "current"),
    "Q2": ("last operation record in the interval", {"session", "interval", "sequence"}, "current"),
    "Q3": ("attachment count and contributing IDs", {"session", "interval"}, "prefix or checked summary"),
    "Q4": ("ordered operation records with observation times", {"session", "interval", "time", "sequence"}, "prefix"),
    "Q5": ("source record for current SDK state", {"session", "interval", "version"}, "current root"),
    "Q6": ("recount attachments from received source events", {"session", "interval", "sequence"}, "prefix"),
    "Q7": ("attached parts in declared scope", {"session", "interval"}, "current or replay"),
    "Q8": ("current target and documented suitability", {"session", "interval"}, "current or replay"),
    "Q9": ("detach/reattach events for the same part", {"session", "interval", "sequence"}, "prefix"),
    "Q10": ("known detached required parts", {"session", "interval"}, "complete catalog and current or replay"),
    "Q11": ("explicit or uniquely linked speech part", {"session", "interval", "version"}, "current relations and speech"),
    "Q12": ("explicit speech phase", {"session", "interval", "version"}, "current relations and speech"),
    "Q13": ("confirmed preceding operation and phase at speech", {"session", "interval", "version", "time", "sequence"}, "prefix"),
    "Q14": ("confirmed operation following annotated instruction", {"session", "interval", "version", "time", "sequence"}, "prefix"),
}


def receive(packet, at, condition):
    if condition in ("F", "W"):
        return Receiver(encode(deliver(packet, condition, at)))
    candidates = [f["index"] for f in packet["tokens"][1:at]
                  if any(e["kind"] == "operation" and e["action"] == "attach" for e in f["events"])
                  == (condition == "RA")]
    if not candidates:
        return None
    missing = candidates[-1]
    frames = [f for f in packet["tokens"][:at+1] if f["index"] != missing]
    body = {**packet, "tokens": frames, "delivery": {
        "contract": "R", "at_s": at, "indices": [f["index"] for f in frames], "lost": missing}}
    return Receiver(encode(body))


def visible(receiver, choice, q, request, meta, source_count):
    """Keep transport framing for replay, but record the semantic fields offered to the judgment."""
    fields = set()
    if "state" in choice:
        fields.update(("attachment", "speech"))
    if "events" in choice:
        fields.add("history")
    if "relations" in choice:
        fields.add("relations")
    if q in ("Q11", "Q12", "Q13", "Q14") and "events" in choice:
        fields.add("speech")
    payload = project(receiver, {"fields": sorted(fields), "question": q, "evidence": "records", "reason": "ablation"})
    frames = payload["token"]["tokens"]
    if "state" not in choice:
        for frame in frames:
            snap = frame["snapshot"]
            snap["state_end"] = {}
            active = {e["evidence_id"] for e in snap["relations"].values()}
            snap["evidence"] = {i: e for i,e in snap["evidence"].items() if i in active}
    if "references" in choice and request.get("root_mode") == "external":
        # Simulate a versioned lookup for IDs visible in the received representation.
        # The store contains only roots already available at the common receiver.
        roots = frames[-1]["snapshot"]["evidence"]
        refs = {eid: sha256(encode(e)).hexdigest() for eid,e in roots.items()}
        payload["references"] = refs
        payload["token"]["tokens"][-1]["snapshot"]["evidence"] = {}
    payload["semantic_metadata"] = {k: v for k, v in {
        "session": [receiver.meta["session_id"], receiver.meta["clock_id"]],
        "interval": receiver.at, "time": receiver.tokens[-1]["at_s"],
        "version": [receiver.at, receiver.snapshot["last_sequence"]],
        "sequence": receiver.snapshot["last_sequence"],
    }.items() if k in meta}
    payload["observation_gap"] = not receiver.ready
    if int(q[1:]) <= 6:
        task = request["task"]
        frames = [{"index": f["index"], **({"events": [
            e for e in f["events"] if e["kind"] == "operation" or
            (e["kind"] == "process" and e["process_id"] == task)]} if "events" in choice else {})}
                  for f in payload["token"]["tokens"]]
        if "state" in choice:
            phase = receiver.snapshot["state_end"].get(key("process", task, "state"))
            if phase and phase["value"] is not None:
                frames[-1]["state"] = [phase["value"] == "completed", phase["evidence_id"]]
                record = receiver.evidence.get(phase["evidence_id"])
                if record and request.get("root_mode") != "external":
                    frames[-1]["root"] = record
                elif record and "references" in choice:
                    payload["basic_reference"] = {"id": phase["evidence_id"], "sha256": sha256(encode(record)).hexdigest()}
            if source_count is not None:
                frames[-1]["count"] = source_count
        payload["basic_frames"] = frames
    return payload


def variant_answer(q, request, choice, payload, fetch_root):
    # The evaluator receives only the serialized projection. The optional
    # retrieval capability resolves the explicit reference by ID and digest.
    meta = payload["semantic_metadata"].keys()
    if "references" in choice and not {"session", "version"} <= meta:
        return None, "invalid-reference-binding"
    missing = CONTRACT[q][1] - meta
    if missing:
        return None, "missing-metadata:" + ",".join(sorted(missing))
    if payload["observation_gap"]:
        return None, "source-observation-gap"
    if request.get("root_mode") == "external" and "references" not in choice:
        return None, "root-retrieval-disabled"
    if payload.get("references"):
        evidence = payload["token"]["tokens"][-1]["snapshot"]["evidence"]
        for eid, checksum in payload["references"].items():
            record = fetch_root(eid)
            if record is None or sha256(encode(record)).hexdigest() != checksum:
                return None, "external-root-unavailable"
            evidence[eid] = record
    if int(q[1:]) >= 7:
        result = evaluate_payload(payload, request)
        return (result["value"], "known", result["evidence_ids"]) if result["status"] == "known" else (None, result["reason"], [])
    frames = payload["basic_frames"]
    ref = payload.get("basic_reference")
    if q == "Q5" and request.get("root_mode") == "external" and not ref:
        return None, "external-reference-unavailable", []
    if ref:
        record = fetch_root(ref["id"])
        if record is None or sha256(encode(record)).hexdigest() != ref["sha256"]:
            return None, "external-root-unavailable", []
        frames[-1] = {**frames[-1], "root": record}
    value = basic_answer(q, encode(frames))
    return value, "known" if value is not None else "required-state-or-history-unavailable", []


def masks():
    for mask in product((False, True), repeat=len(ELEMENTS)):
        yield tuple(e for e, keep in zip(ELEMENTS, mask) if keep)


def run(packet, design):
    rows = []
    labels = design["cases"]
    for case in labels:
        q = case["request"]["q"]
        at = case["at"]
        # Sender aggregate comes from observations at or before the requested boundary, not annotations.
        roots = [e["event_id"] for f in packet["tokens"][:at+1] for e in f["events"]
                 if e["kind"] == "operation" and e["action"] == "attach"]
        count = [len(roots), roots] if not packet["tokens"][at]["snapshot"]["observation_gap"] else None
        for condition in ("F", "W", "RA", "RE"):
            rc = receive(packet, at, condition)
            if rc is None:
                continue
            truth = case["expected"].get(condition, case["expected"].get("all"))
            if not isinstance(truth, dict):
                raise ValueError("Each applicable condition requires a label")
            for choice in masks():
                meta = META if "metadata" in choice else frozenset()
                measure(rows, rc, case, condition, truth, choice, meta, count)
            bound = ELEMENTS if case["request"].get("root_mode")=="external" else ELEMENTS[:-1]
            for field in sorted(META):
                measure(rows, rc, case, condition, truth, bound, META-{field}, count, field)
    return rows


def measure(rows, rc, case, condition, truth, choice, meta, count, omitted=None):
    request = case["request"]
    q = request["q"]
    started = perf_counter_ns()
    payload = visible(rc, choice, q, request, meta, count)
    wire = ({k: v for k, v in payload.items() if k not in {"token", "references"}}
            if "basic_frames" in payload else payload)
    serialized = encode(wire)
    size = len(serialized)
    result = variant_answer(q, request, choice, json.loads(serialized),
                            rc.evidence.get if request.get("root_mode") == "external" else lambda _eid: None)
    elapsed = perf_counter_ns()-started
    answer, reason = result[:2]
    evidence_ok = set(truth.get("roots", ())) <= set(result[2] if len(result) == 3 else [])
    invalid = reason.startswith("invalid-")
    status = ("invalid" if invalid else "hold" if answer is None else
              "correct" if "value" in truth and answer == truth["value"] and evidence_ok else "wrong")
    rows.append(dict(case=case["id"], q=q, condition=condition, elements=list(choice),
                     metadata_removed=omitted, status=status, reason=reason,
                     root_mode=request.get("root_mode", "inline"),
                     label_has_answer="value" in truth, bytes=size,
                     evidence_fulfilled=evidence_ok if answer is not None else None,
                     elapsed_ns=elapsed,
                     answer=answer))


def minima(rows):
    candidates = [r for r in rows if r["status"] == "correct" and r["metadata_removed"] is None]
    if not candidates:
        return {"by_count": [], "by_bytes": [], "inclusion_minimal": []}
    by_count = min(len(r["elements"]) for r in candidates)
    by_bytes = min(r["bytes"] for r in candidates)
    return {
        "by_count": [r["elements"] for r in candidates if len(r["elements"]) == by_count],
        "by_bytes": [r["elements"] for r in candidates if r["bytes"] == by_bytes],
        "inclusion_minimal": [r["elements"] for r in candidates if not any(
            set(other["elements"]) < set(r["elements"]) for other in candidates)],
    }
