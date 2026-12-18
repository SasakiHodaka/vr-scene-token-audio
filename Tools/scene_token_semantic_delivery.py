"""Rebuild derived state from checkpoint evidence or consecutive observations."""
from copy import deepcopy

import scene_token_columns as columns
from scene_token_collaboration import consecutive_updates, export_frame, unity_frame
from scene_token_window_delta import MissingBase, context, digest
from unity_observation_pipeline import ObservationTokenBuilder, TOKEN, encode, load_json

SCHEMA = "scene-token-semantic-delivery/1"
MAX_ROWS = 256
INVALID = (KeyError, ValueError, TypeError, AttributeError, IndexError, OverflowError, RecursionError)


def restore(message, previous, limit):
    if message["schema"] != SCHEMA or type(message["columns"]) is not bool:
        raise ValueError("Unexpected semantic delivery")
    base = message.get("base_sha256")
    frame = {key: message[key] for key in ("index", "at_s", "update_sequence") if key in message}
    if base is not None:
        if previous is None:
            raise MissingBase("No previous token")
        before = digest(previous)
        if before == message["sha256"]:
            return previous
        if before != base or not consecutive_updates(frame, previous["metadata"]):
            raise MissingBase("Wrong reconstruction base")
        meta = context(previous)
    else:
        meta = message["context"]
    if len(message["events"]) + len(message.get("evidence", [])) > MAX_ROWS:
        raise ValueError("Reconstruction budget exceeded")
    convert = columns.unpack if message["columns"] else lambda row: row
    events = [convert(row) for row in message["events"]]
    builder = ObservationTokenBuilder(meta, meta)
    if builder.meta != meta:
        raise ValueError("Unsupported reconstruction context")
    if base is not None:
        builder.snapshot = deepcopy(unity_frame(previous)["snapshot"])
        builder.observed = builder.snapshot["evidence"].copy()
        records = events
    else:
        roots = [convert(row) for row in message["evidence"]]
        records = sorted(roots + events, key=lambda row: row["sequence"])
    snapshot = builder.frame(frame["index"], records)["snapshot"]
    frame.update(snapshot=snapshot, events=events)
    token = export_frame({"schema": TOKEN, "metadata": meta}, frame, message["references"])
    if len(encode(token)) > limit or digest(token) != message["sha256"]:
        raise ValueError("Reconstruction failed")
    return token


def shortest(token, previous, fallback, compact, limit):
    """Omit state only after local replay proves exact reconstruction."""
    if len(encode(token)) > limit:
        return fallback
    convert = columns.pack if compact else lambda row: row
    meta = token["metadata"]
    message = {key: meta[key] for key in ("index", "at_s", "update_sequence") if key in meta}
    message.update(schema=SCHEMA, columns=compact, sha256=digest(token),
                   references=token["references"], events=[convert(row) for row in token["events"]])
    if previous is None:
        ids = {row["event_id"] for row in token["events"]}
        message.update(context=context(token), evidence=[convert(row) for key, row in
                       sorted(meta["evidence"].items()) if key not in ids])
    else:
        message["base_sha256"] = digest(previous)
    wire = encode(message)
    if len(wire) >= len(fallback) or len(wire) > limit:
        return fallback
    try:
        if encode(restore(load_json(wire), previous, limit)) == encode(token):
            return wire
    except INVALID:
        # A retraction or historical cell can depend on observations no longer retained.
        pass
    return fallback
