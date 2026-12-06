"""Extend a receiver's projection at the same source version and boundary."""

from hashlib import sha256

from unity_observation_pipeline import encode, load_json


SCHEMA = "scene-token-projection-increment/1"
SECTIONS = ("state_end", "process_states", "relations", "evidence")


def fingerprint(packet):
    return sha256(encode(packet)).hexdigest()


def additions(before, after):
    if any(key not in after or after[key] != value for key, value in before.items()):
        raise ValueError("Projection removed or changed an accepted item")
    return {key: value for key, value in after.items() if key not in before}


def events_by_id(frame):
    return {event["event_id"]: event for event in frame["events"]}


def make_increment(before, after):
    for name in ("schema", "metadata", "delivery"):
        if before[name] != after[name]:
            raise ValueError("Projection source or coverage changed")
    updates = []
    for previous, current in zip(before["tokens"], after["tokens"], strict=True):
        index = previous["index"]
        if index != current["index"] or previous["at_s"] != current["at_s"]:
            raise ValueError("Projection boundaries changed")
        left, right = previous["snapshot"], current["snapshot"]
        if {k: v for k, v in left.items() if k not in SECTIONS} != {
                k: v for k, v in right.items() if k not in SECTIONS}:
            raise ValueError("Projection state version changed")
        sections = {name: value for name in SECTIONS if (value := additions(left[name], right[name]))}
        events = additions(events_by_id(previous), events_by_id(current))
        if sections or events:
            updates.append({"index": index, "sections": sections, "events": list(events.values())})
    return {"schema": SCHEMA, "base": fingerprint(before), "result": fingerprint(after), "updates": updates}


def apply_increment(before, increment):
    if increment["schema"] != SCHEMA or increment["base"] != fingerprint(before):
        raise ValueError("Stale or incompatible projection base")
    updates = {item["index"]: item for item in increment["updates"]}
    if len(updates) != len(increment["updates"]):
        raise ValueError("Duplicate projection window")
    frames = []
    for frame in before["tokens"]:
        update = updates.pop(frame["index"], None)
        if update is None:
            frames.append(frame)
            continue
        snapshot = dict(frame["snapshot"])
        for name, added in update["sections"].items():
            if name not in SECTIONS or snapshot[name].keys() & added.keys():
                raise ValueError("Conflicting projection cell")
            snapshot[name] = {**snapshot[name], **added}
        events = events_by_id(frame)
        sequences = {event["sequence"] for event in events.values()}
        for event in update["events"]:
            if (event["event_id"] in events or event["sequence"] in sequences
                    or event["observed_at_s"] > frame["at_s"]):
                raise ValueError("Conflicting or future projection event")
            events[event["event_id"]] = event
            sequences.add(event["sequence"])
        frames.append({**frame, "snapshot": snapshot,
                       "events": sorted(events.values(), key=lambda event: event["sequence"])})
    result = {**before, "tokens": frames}
    if updates or increment["result"] != fingerprint(result):
        raise ValueError("Incomplete or invalid projection increment")
    return result


def extend(before, expected):
    """Round-trip the increment over the same JSON path used for delivery."""
    wire = encode(make_increment(before, expected))
    return wire, apply_increment(before, load_json(wire))


def projection_response(delivery, request):
    """Stateless projection negotiation. The sender independently verifies the base."""
    from scene_token_composition_view import AXES, project

    allowed = set(AXES) | {"tracking"}
    requested, held = request["fields"], request.get("held", [])
    for fields in (requested, held):
        if not isinstance(fields, list) or any(not isinstance(name, str) or name not in allowed for name in fields):
            raise ValueError("Invalid projection fields")
    if not requested or set(requested) & set(held):
        raise ValueError("Request only fields that are not already held")
    expanded = project(delivery, set(requested) | set(held))
    if not held:
        return {"projection": expanded}
    base = project(delivery, set(held))
    if request.get("base") != fingerprint(base):
        return None
    return {"increment": make_increment(base, expanded)}
