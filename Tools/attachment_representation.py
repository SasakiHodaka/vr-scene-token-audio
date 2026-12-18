"""Attachment representations with explicit trust, time and coverage contracts."""
from hashlib import sha256

from unity_observation_pipeline import encode, key, present, reduce

PROOFS = {"state", "root", "transition", "independent"}
METHODS = ("snapshot", "history", "delta")


def stamp(meta, at, part):
    return {"session_id": meta["session_id"], "clock_id": meta["clock_id"],
            "at": at, "part": part}


def fingerprint(checkpoint):
    return sha256(encode(checkpoint)).hexdigest()


def checkpoint(receiver, part):
    cell = receiver.snapshot["state_end"].get(key("attachment", part, "connection"))
    if not receiver.ready or not cell or cell["value"] is None:
        return None
    return {"stamp": stamp(receiver.meta, receiver.at, part), "cell": cell}


def is_connection(event, part):
    return (event.get("object_id") == part and
            ((event["kind"] == "operation" and event["action"] in {"attach", "detach"})
             or (event["kind"] == "native" and (event.get("source"), event.get("action")) in {
                 ("attachment_point", "attachment_snapshot"), ("sdk_connection_snapshot", "attached_snapshot"),
                 ("sdk_connection_snapshot", "unattached_snapshot"), ("explicit_connection_marker", "unattached_snapshot"),
             })))


def offer(receiver, part, cache_stamp=None, proof="root"):
    """Create candidate messages from available observations. A quote conveys metadata and length only."""
    if proof not in PROOFS or not present(part):
        raise ValueError("Unsupported attachment request")
    target = stamp(receiver.meta, receiver.at, part)
    current = checkpoint(receiver, part)
    if not receiver.ready:
        return {}
    candidates = {}
    if current:
        eid = current["cell"]["evidence_id"]
        root = receiver.evidence.get(eid)
        candidates["snapshot"] = {"method": "snapshot", "target": target, "cell": current["cell"]}
        if root is not None and proof != "state":
            candidates["snapshot"]["root"] = root
    base_at = None
    if cache_stamp and type(cache_stamp.get("at")) is int:
        t = cache_stamp["at"]
        if 0 <= t < receiver.at and cache_stamp == stamp(receiver.meta, t, part):
            base_at = t
    for method, start in (("history", 0), ("delta", None if base_at is None else base_at + 1)):
        if start is None:
            continue
        frames = [f for f in receiver.tokens if f["index"] >= start]
        if [f["index"] for f in frames] != list(range(start, receiver.tokens[-1]["index"] + 1)):
            continue
        message = {"method": method, "target": target, "coverage": [start, receiver.at],
                   "events": [e for f in frames for e in f["events"] if is_connection(e, part)]}
        if method == "delta":
            base = next((f for f in receiver.tokens if f["index"] == base_at), None)
            cell = base["snapshot"]["state_end"].get(key("attachment", part, "connection")) if base else None
            if not cell or cell["value"] is None or base["snapshot"]["observation_gap"]:
                continue
            message["base_sha256"] = fingerprint({"stamp": cache_stamp, "cell": cell})
        candidates[method] = message
    return candidates


def quotes(candidates):
    return {name: {"bytes": len(encode(message)), "root": "root" in message,
                   "base_sha256": message.get("base_sha256")} for name, message in candidates.items()}


def eligible(method, quote, proof, cache_hash):
    if method == "snapshot":
        return proof == "state" or (proof == "root" and quote["root"])
    if method == "history":
        return True
    return proof in {"state", "transition"} and bool(cache_hash) and cache_hash == quote["base_sha256"]


def choose(offers, proof, cache_hash=None):
    """Decide from request and quotes, without decoded values or expected answers."""
    accepted = [(row["bytes"], name) for name, row in offers.items()
                if eligible(name, row, proof, cache_hash)]
    if not accepted:
        return {"method": None, "reason": {"independent": "complete-history-required",
                "transition": "verified-base-and-contiguous-delta-or-history-required",
                "root": "matching-root-or-complete-history-required",
                "state": "observed-state-or-complete-history-required"}[proof]}
    return {"method": min(accepted)[1], "reason": "smallest-eligible-payload"}


def reconstruct(message, expected, proof, cache=None):
    """Validate target and replay source observations using the common reducer."""
    if not message or message.get("target") != expected:
        return {"status": "hold", "reason": "target-mismatch-or-missing"}
    method = message["method"]
    part = expected["part"]
    state_key = key("attachment", part, "connection")
    cache_hash = fingerprint(cache) if cache else None
    if method not in METHODS or not eligible(method, quotes({method: message})[method], proof, cache_hash):
        return {"status": "hold", "reason": "proof-or-base-mismatch"}
    if method == "snapshot":
        cell = message["cell"]
        root = message.get("root")
        if root is not None:
            replay = {"state_end": {}}
            if (not is_connection(root, part) or root["event_id"] != cell["evidence_id"]
                    or root["session_id"] != expected["session_id"] or root["clock_id"] != expected["clock_id"]
                    or root["observed_at_s"] > expected["at"]):
                return {"status": "hold", "reason": "snapshot-root-mismatch"}
            reduce(replay, root, expected)
            if replay["state_end"].get(state_key) != cell:
                return {"status": "hold", "reason": "snapshot-root-mismatch"}
    else:
        if method == "delta" and cache["stamp"] != stamp(expected, cache["stamp"]["at"], part):
            return {"status": "hold", "reason": "cache-identity-mismatch"}
        start = 0 if method == "history" else cache["stamp"]["at"] + 1
        if message.get("coverage") != [start, expected["at"]] or start > expected["at"]:
            return {"status": "hold", "reason": "coverage-mismatch"}
        state = {"state_end": {} if method == "history" else {state_key: cache["cell"]}}
        sequence = 0
        observed_at = -1
        for event in message["events"]:
            when = event["observed_at_s"]
            if (not is_connection(event, part) or event["session_id"] != expected["session_id"]
                    or event["clock_id"] != expected["clock_id"] or not start - 1 < when <= expected["at"]
                    or when < observed_at or event["sequence"] <= sequence):
                return {"status": "hold", "reason": "event-identity-order-or-time-mismatch"}
            reduce(state, event, expected)
            sequence, observed_at = event["sequence"], when
        cell = state["state_end"].get(state_key)
    if not cell or cell["value"] is None:
        return {"status": "hold", "reason": "attachment-unobserved-or-conflicting"}
    if cell["value"]["attached"] and not present(cell["value"]["target_id"]):
        return {"status": "hold", "reason": "attachment-target-unobserved"}
    return {"status": "known", "value": cell["value"], "evidence_id": cell["evidence_id"],
            "observed_at_s": cell["observed_at_s"],
            "basis": {"snapshot": "source-record" if message.get("root") else "declared-state",
                      "history": "independent-replay", "delta": "replay-from-verified-cache"}[method]}
