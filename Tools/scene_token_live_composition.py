"""Project a received v1 handoff snapshot using the frozen selection rules."""
import hashlib
import math

from compare_composition_contract import select
from unity_observation_pipeline import encode

MAX_WINDOW_AGE_S = 3


def project_handoff(receiver, query, accepted_age):
    worker, process = query["worker"], query["process"]
    if not all(value and len(value) <= 128 for value in (worker, process)):
        raise ValueError("Worker and process are required")
    deadline = float(query["deadline"])
    if not math.isfinite(deadline) or not 0 < deadline <= MAX_WINDOW_AGE_S:
        raise ValueError("Deadline must be in (0, 3] seconds")
    if not receiver.ready or accepted_age >= deadline:
        return {"status": "hold", "reason": "gap-or-receive-window-expired"}
    mode = query.get("mode", "initial")
    if mode not in ("initial", "reference"):
        raise ValueError("Unknown retrieval mode")
    fields, representation, delivery = select({
        "purpose": "handoff", "deadline": deadline, "reference_budget": 1,
        "root_required": query.get("root") == "1", "joining": query.get("joining") == "1",
        "audit_later": query.get("audit") == "1",
    })
    results = {
        "assignee": receiver.query({"kind": "assigned", "worker": worker}),
        "process_state": receiver.query({"kind": "state", "domain": "process",
                                         "entity": process, "field": "state"}),
    }
    if results["assignee"]["value"] != process:
        return {"status": "hold", "reason": "worker-process-assignment-unconfirmed"}
    evidence = {}
    values = {}
    roots_by_field = {}
    for field in fields:
        result = results[field]
        roots = result["evidence_ids"]
        if result["status"] != "known" or not result["trace_complete"] or not roots:
            return {"status": "hold", "reason": "required-observation-unavailable"}
        for root in roots:
            observation = receiver.evidence[root]
            if not 0 <= receiver.at - observation["observed_at_s"] <= MAX_WINDOW_AGE_S:
                return {"status": "hold", "reason": "observation-too-old-at-token-boundary"}
            evidence[root] = observation
        values[field] = worker if field == "assignee" else result["value"]
        roots_by_field[field] = roots
    stamp = {"session_id": receiver.meta["session_id"], "clock_id": receiver.meta["clock_id"],
             "window": receiver.at, "observation_version": receiver.snapshot["last_sequence"],
             "request_version": query["version"]}
    detail = {"stamp": stamp, "facts": values, "roots_by_field": roots_by_field, "evidence": evidence}
    reference = hashlib.sha256(encode(detail)).hexdigest()
    if mode == "reference":
        if delivery != "demand" or query.get("reference") != reference:
            return {"status": "hold", "reason": "reference-or-version-changed"}
        return {"status": "ready", "detail": detail}
    payload = {"status": "ready", "stamp": stamp, "representation": representation,
               "delivery": delivery}
    if representation == "detail":
        payload["detail"] = detail
    if representation == "summary_reference":
        payload["summary"] = values
    if delivery == "demand":
        payload["reference"] = reference
    return payload

