"""Compose qualified Scene Token fragments from observed, versioned data."""
from hashlib import sha256
from itertools import product
import math

from attachment_representation import eligible, offer, quotes, stamp
from relation_scene_token import select
from unity_observation_pipeline import encode, key, normalize_target_id, present

TASKS = {"assembly", "inspection", "repair"}
ROLES = {"learner", "expert", "ai", "observer"}
SKILLS = {"unknown", "novice", "experienced"}
STAGES = {"before", "during", "after"}
PROOFS = {"state", "root", "reference", "transition", "independent"}

CONTRACTS = {
    "attachment": {"formats": ["snapshot", "history", "delta"], "precision": ["target"]},
    "position": {"formats": ["xyz", "horizontal-side"], "precision": ["xyz", "side"]},
    "speech-target": {"formats": ["direct-relation", "relation-path"], "precision": ["part"]},
    "operations": {"formats": ["observed-history", "operation-counts", "target-sequence"],
                   "precision": ["timed", "ordered", "target-order", "counts"]},
}

# One fragment schema is shared across recipients. Only the requested precision
# and evidence burden change; profiles never manufacture unavailable evidence.
PURPOSE_DEFAULTS = {
    "learner": {"attachment": ("target", "state"), "position": ("xyz", "state"),
                "speech-target": ("part", "state"), "operations": ("target-order", "state")},
    "expert": {"attachment": ("target", "root"), "position": ("xyz", "root"),
               "speech-target": ("part", "root"), "operations": ("timed", "root")},
    "learner_experienced": {"attachment": ("target", "root"), "position": ("xyz", "root"),
                            "speech-target": ("part", "root"), "operations": ("ordered", "root")},
    "ai": {"attachment": ("target", "root"), "position": ("xyz", "root"),
           "speech-target": ("part", "root"), "operations": ("timed", "root")},
    "observer": {"attachment": ("target", "state"), "position": ("side", "reference"),
                 "speech-target": ("part", "reference"), "operations": ("counts", "reference")},
}

# Task and stage refine the role default while retaining one fragment contract.
# Explicit request values remain authoritative. These are conservative routing
# defaults; their comparative benefit is an evaluation question, not a claim.
TASK_DEFAULTS = {
    "inspection": {"attachment": (None, "root"), "position": ("xyz", "root"),
                   "speech-target": ("part", "root"), "operations": ("timed", "root")},
    "repair": {"attachment": (None, "root"), "position": ("xyz", "root"),
               "speech-target": ("part", "root"), "operations": ("timed", "root")},
}
STAGE_DEFAULTS = {
    "before": {"operations": ("target-order", None)},
    "after": {"attachment": (None, "root"), "operations": ("timed", "root")},
}


def digest(value):
    return sha256(encode(value)).hexdigest()


def normalize(request):
    purpose = request["purpose"]
    if purpose not in CONTRACTS:
        raise ValueError("Unsupported purpose")
    context = {field: request.get(field, default) for field, default in
               (("task", "assembly"), ("role", "expert"), ("skill", "unknown"), ("stage", "during"))}
    if any(context[k] not in choices for k, choices in
           zip(("task", "role", "skill", "stage"), (TASKS, ROLES, SKILLS, STAGES))):
        raise ValueError("Unsupported context label")
    profile = ("learner_experienced" if context["role"] == "learner"
               and context["skill"] == "experienced" else context["role"])
    defaults = list(PURPOSE_DEFAULTS[profile][purpose])
    basis = {"precision": "recipient_default", "proof": "recipient_default"}
    for label, overrides in (("task", TASK_DEFAULTS.get(context["task"], {})),
                             ("stage", STAGE_DEFAULTS.get(context["stage"], {}))):
        values = overrides.get(purpose)
        if values:
            for index, field in enumerate(("precision", "proof")):
                if values[index] is not None:
                    defaults[index] = values[index]
                    basis[field] = f"{label}_default"
    precision = request.get("precision", defaults[0])
    proof = request.get("proof", defaults[1])
    # Attachment references need a state/root payload, while the compact
    # observer profile is allowed to use state evidence without root transfer.
    if purpose == "attachment" and proof == "reference":
        proof = "state"
    subject = request["subject"]
    if not present(subject) or len(subject) > 256:
        raise ValueError("A stable subject ID is required")
    if precision not in CONTRACTS[purpose]["precision"] or proof not in PROOFS:
        raise ValueError("Unsupported precision or evidence contract")
    if purpose != "attachment" and proof in {"transition", "independent"}:
        raise ValueError("Replay proof is currently defined for attachment")
    if purpose == "attachment" and proof == "reference":
        raise ValueError("Use root proof for attachment")
    max_age = request.get("max_age", 3)
    if type(max_age) not in (int, float) or not math.isfinite(max_age) or max_age < 0:
        raise ValueError("Invalid observation age")
    return {**request, **context, "precision": precision, "proof": proof,
            "selection_basis": {field: "explicit" if field in request else basis[field]
                                for field in ("precision", "proof")}}


def source_version(receiver):
    return {"session_id": receiver.meta["session_id"], "clock_id": receiver.meta["clock_id"],
            "at": receiver.at, "sequence": receiver.snapshot["last_sequence"]}


def evidence(receiver, ids, proof):
    if proof == "state":
        return {"ids": ids}
    if not all(eid in receiver.evidence and "event_id" in receiver.evidence[eid] for eid in ids):
        return None
    if proof == "root":
        return {"ids": ids, "records": {eid: receiver.evidence[eid] for eid in ids}}
    return {"ids": ids, "references": {eid: digest(receiver.evidence[eid]) for eid in ids}}


def fragment(receiver, request, name, value, roots):
    trace = evidence(receiver, sorted(set(roots)), request["proof"])
    if trace is None:
        return None
    return {"format": name, "purpose": request["purpose"], "subject": request["subject"],
            "version": source_version(receiver), "precision": request["precision"], "value": value,
            "proof": request["proof"], "evidence": trace}


def representations(receiver, request):
    """Generate alternatives and explain rejections before choosing a payload."""
    purpose, subject, precision, proof = (request[k] for k in ("purpose", "subject", "precision", "proof"))
    if not receiver.ready:
        return {}, {"all": "source-observation-gap"}
    candidates, rejected = {}, {}

    def add(name, value, ids):
        item = fragment(receiver, request, name, value, ids)
        if item is None:
            rejected[name] = "root-record-unavailable"
        else:
            candidates[name] = item

    if purpose == "attachment":
        offers = offer(receiver, subject, request.get("cache_stamp"), proof)
        listing = quotes(offers)
        for name in CONTRACTS[purpose]["formats"]:
            if name not in offers:
                rejected[name] = "state-or-required-intervals-unavailable"
            elif eligible(name, listing[name], proof, request.get("cache_sha256")):
                candidates[name] = {"format": name, "purpose": purpose, "subject": subject,
                                    "version": source_version(receiver), "proof": proof, "attachment": offers[name]}
            else:
                rejected[name] = "evidence-or-baseline-does-not-meet-request"
    elif purpose == "position":
        current = receiver.snapshot["state_end"].get(key("object", subject, "position"))
        if not current or current["value"] is None:
            return {}, {"all": "position-unobserved"}
        if receiver.at - current["observed_at_s"] > request.get("max_age", 3):
            return {}, {"all": "position-stale"}
        position = current["value"]
        if precision == "xyz":
            add("xyz", position, [current["evidence_id"]])
            rejected["horizontal-side"] = "insufficient-spatial-precision"
        else:
            # Relative to Unity world x=0, not to the observer's facing.
            side = "positive-x" if position["x"] > 0 else "negative-x" if position["x"] < 0 else "on-plane"
            add("horizontal-side", side, [current["evidence_id"]])
            add("xyz", position, [current["evidence_id"]])
    elif purpose == "speech-target":
        direct = select(receiver.snapshot, "refers_to_part", subject, receiver.at)
        if direct["status"] == "known":
            add("direct-relation", direct["value"], direct["evidence_ids"])
        else:
            rejected["direct-relation"] = direct["status"]
        phase = select(receiver.snapshot, "refers_to", subject, receiver.at)
        indirect = (select(receiver.snapshot, "uses_part", phase["value"], receiver.at)
                    if phase["status"] == "known" else None)
        if (indirect and indirect["status"] == "known" and direct["status"] == "known"
                and direct["value"] != indirect["value"]):
            # Keep the explicit source authoritative; expose the disagreement.
            rejected["relation-path"] = "different-from-explicit-target"
        elif direct["evidence_ids"] and direct["status"] != "known":
            rejected["relation-path"] = "explicit-target-unresolved"
        elif indirect and indirect["status"] == "known":
            add("relation-path", indirect["value"], phase["evidence_ids"] + indirect["evidence_ids"])
        else:
            unresolved = phase if indirect is None else indirect
            rejected["relation-path"] = (unresolved["reason"] if unresolved["evidence_ids"]
                                         else "relation-path-incomplete")
    else:
        start = request.get("from", 0)
        if type(start) is not int or not 0 <= start <= receiver.at:
            raise ValueError("Invalid history range")
        frames = [frame for frame in receiver.tokens if frame["index"] >= start]
        if [f["index"] for f in frames] != list(range(start, receiver.tokens[-1]["index"] + 1)):
            return {}, {"all": "requested-history-incomplete"}
        operations = [e for f in frames for e in f["events"]
                      if e["kind"] == "operation" and e["object_id"] == subject]
        ids = [e["event_id"] for e in operations]
        if precision == "target-order":
            # Compact order spine: retain attachment targets while omitting action/time details.
            # Empty IDs in Unity callback records mean "target not observed", not an empty target.
            targets = [normalize_target_id(event.get("target_id")) for event in operations]
            if not any(target is not None for target in targets):
                rejected["target-sequence"] = "all-target-identifiers-unavailable"
            else:
                add("target-sequence", {"range": [start, receiver.at],
                                        "targets": targets}, ids)
            rejected["observed-history"] = "action-and-time-fields-not-requested"
            rejected["operation-counts"] = "target-order-requested"
        else:
            values = {"range": [start, receiver.at], "operations": [
                {"id": e["event_id"], "action": e["action"], "sequence": e["sequence"],
                 **({"time": e["observed_at_s"]} if precision == "timed" else {})} for e in operations]}
            add("observed-history", values, ids)
        if precision == "counts":
            counts = {}
            for e in operations:
                counts[e["action"]] = counts.get(e["action"], 0) + 1
            add("operation-counts", {"range": [start, receiver.at], "counts": counts}, ids)
        elif precision not in ("target-order",):
            rejected["operation-counts"] = "order-or-timing-required"
    return candidates, rejected


def compose(receiver, requests):
    if not isinstance(requests, list) or not 1 <= len(requests) <= 5:
        raise ValueError("Provide one to five judgments")
    normalized = [normalize(r) for r in requests]
    pairs = [representations(receiver, r) for r in normalized]
    # Compare complete batch encodings after deduplicating exact fragments.
    options = [list(candidates) or [None] for candidates, _ in pairs]
    def package(names):
        payloads, indices = {}, []
        for name, (candidates, _) in zip(names, pairs):
            if name is None:
                indices.append(None)
            else:
                item = candidates[name]
                identifier = digest(item)
                payloads[identifier] = item
                indices.append(identifier)
        return {"fragments": payloads, "judgments": indices}
    ranked = min((len(encode(package(names))), tuple(n or "" for n in names), names)
                 for names in product(*options))
    selected = ranked[2]
    result = package(selected)
    result["version"] = source_version(receiver)
    result["decisions"] = [
        {"purpose": r["purpose"], "context": {k: r[k] for k in ("task", "role", "skill", "stage")},
         "selection_basis": r["selection_basis"], "precision": r["precision"], "proof": r["proof"],
         "selected": name, "reason": "smallest-eligible-batch" if name else "insufficient-information",
         "rejected": {**rejected, **{k: "eligible-but-not-selected" for k in choices if k != name}}}
        for r, (choices, rejected), name in zip(normalized, pairs, selected)]
    return result


def resolve_references(fragment, version, records):
    if fragment["version"] != version:
        return {"status": "hold", "reason": "reference-version-changed"}
    refs = fragment["evidence"].get("references", {})
    missing = [eid for eid, h in refs.items() if eid not in records or digest(records[eid]) != h]
    if missing:
        return {"status": "hold", "reason": "missing-or-invalid-root", "missing": missing}
    return {"status": "known", "value": judgment_value(fragment), "records": {eid: records[eid] for eid in refs}}


def judgment_value(fragment):
    value = fragment["value"]
    if fragment["purpose"] == "position" and fragment["precision"] == "side" and fragment["format"] == "xyz":
        return "positive-x" if value["x"] > 0 else "negative-x" if value["x"] < 0 else "on-plane"
    if fragment["purpose"] == "operations" and fragment["precision"] == "counts" and "operations" in value:
        counts = {}
        for event in value["operations"]:
            counts[event["action"]] = counts.get(event["action"], 0) + 1
        return {"range": value["range"], "counts": counts}
    return value
