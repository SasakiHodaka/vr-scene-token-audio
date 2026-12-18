"""Lossless deltas between consecutive periodic windows or numbered event updates."""

from hashlib import sha256

from scene_token_collaboration import consecutive_updates, export_frame, unity_frame
from unity_observation_pipeline import TOKEN, encode


SCHEMA = "scene-token-window-delta/1"
MAPS = ("state_end", "process_states", "relations")
FRAME_METADATA = {"index", "at_s", "last_sequence", "observation_gap", "effective_catalog_version",
                  "effective_catalog_complete", "evidence", "update_sequence", "token_id"}


class MissingBase(ValueError):
    pass


def work_checkpoint(frame):
    """Use process transitions and attachment changes already in the window."""
    return any(event["kind"] == "process" or (
        event["kind"] == "operation" and event.get("action") in {"attach", "detach"})
        for event in frame["events"])


def digest(token):
    return sha256(encode(token)).hexdigest()


def context(token):
    return {name: value for name, value in token["metadata"].items() if name not in FRAME_METADATA}


def export_delta(token, previous):
    before, current = unity_frame(previous), unity_frame(token)
    if context(token) != context(previous) or not consecutive_updates(current, before):
        raise ValueError("Delta needs consecutive updates with identical session context")
    return {"schema": SCHEMA, "base_sha256": digest(previous), "sha256": digest(token),
            "window": encode_window(current, before, delta=True), "references": token["references"]}


def restore_delta(payload, previous):
    if previous is None:
        raise MissingBase("Delta requires a previously accepted window")
    window = payload["window"]
    previous_hash = digest(previous)
    if (payload["sha256"] == previous_hash
            and window["index"] == previous["metadata"]["index"]
            and window.get("update_sequence") == previous["metadata"].get("update_sequence")):
        return previous
    if payload["base_sha256"] != previous_hash:
        raise MissingBase("Delta base differs from the latest accepted window")
    restored = decode_window(window, unity_frame(previous))
    token = export_frame({"schema": TOKEN, "metadata": context(previous)}, restored, payload["references"])
    if payload["sha256"] != digest(token):
        raise ValueError("Delta reconstruction digest mismatch")
    return token



def patch(before, after):
    return {"set": {key: value for key, value in after.items() if key not in before or before[key] != value},
            "remove": sorted(before.keys() - after.keys())}


def encode_window(frame, previous=None, *, delta=False):
    current = frame["snapshot"]
    before = previous["snapshot"] if previous is not None else {}
    evidence = current["evidence"]
    available = {**before.get("evidence", {}), **{e["event_id"]: e for e in frame["events"]}}
    updates = {}
    for name in MAPS:
        updates[name] = patch(before.get(name, {}), current[name]) if delta and previous else current[name]
    return {
        "index": frame["index"], "at_s": frame["at_s"],
        **({"update_sequence": frame["update_sequence"]} if "update_sequence" in frame else {}),
        "base": previous["index"] if previous is not None else None,
        "delta": delta and previous is not None, "events": frame["events"],
        "snapshot": {key: value for key, value in current.items() if key not in (*MAPS, "evidence")},
        "maps": updates, "roots": list(evidence),
        "evidence": {eid: value for eid, value in evidence.items() if available.get(eid) != value},
    }


def decode_window(window, previous=None):
    base = window["base"]
    if base is not None and (previous is None or previous["index"] != base or not consecutive_updates(window, previous)):
        raise ValueError("Missing or out-of-order base window")
    before = previous["snapshot"] if base is not None else {}
    snapshot = dict(window["snapshot"])
    for name, changes in window["maps"].items():
        if window["delta"]:
            cell = dict(before[name])
            for key in changes["remove"]:
                del cell[key]
            cell.update(changes["set"])
        else:
            cell = changes
        snapshot[name] = cell
    available = {**before.get("evidence", {}), **{e["event_id"]: e for e in window["events"]},
                 **window["evidence"]}
    try:
        snapshot["evidence"] = {eid: available[eid] for eid in window["roots"]}
    except KeyError as error:
        raise ValueError("Missing evidence record") from error
    return {"index": window["index"], "at_s": window["at_s"], "events": window["events"],
            **({"update_sequence": window["update_sequence"]} if "update_sequence" in window else {}),
            "snapshot": snapshot}


