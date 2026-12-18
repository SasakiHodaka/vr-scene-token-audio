"""Account for disjoint sections of each actual preview HTTP request body."""
from collections import Counter

import scene_token_columns as columns
import scene_token_semantic_delivery as semantic
from unity_observation_pipeline import encode, load_json


def classify(raw):
    message = load_json(raw)
    if encode(message) != raw:
        raise ValueError("Expected canonical payload")
    if message["schema"] == columns.SCHEMA:
        message = message["body"]
    schema = message["schema"]
    if schema == semantic.SCHEMA:
        full = "base_sha256" not in message
        states, roots, events = [], [message["evidence"]] if full else [], message["events"]
    elif schema == columns.FULL:
        full = True
        states = [message["state"], message["relations"]]
        roots, events = [message["metadata"]["evidence"]], message["events"]
    elif schema == columns.DELTA:
        full = False
        window = message["window"]
        states = [window["maps"], window["snapshot"]]
        roots, events = [window["evidence"], window["roots"]], window["events"]
    else:
        raise ValueError("Unknown delivery")
    parts = dict(events=len(encode(events)), evidence=sum(len(encode(v)) for v in roots),
                 state=sum(len(encode(v)) for v in states))
    parts["other"] = len(raw) - sum(parts.values())
    return dict(kind="full" if full else "delta", derived=schema == semantic.SCHEMA,
                observations=len(events), body_bytes=len(raw), sections=parts)


def summarize(bodies, updates, counts):
    if len(bodies) != len(counts):
        raise ValueError("Missing body measurements")
    groups = {"full": Counter(), "delta": Counter()}
    trace = []
    for raw, update, (request, response) in zip(bodies, updates, counts):
        info = classify(raw)
        if len(raw) != update["payload_bytes"] or len(raw) > request:
            raise ValueError("Body byte mismatch")
        groups[info["kind"]].update(info["sections"])
        groups[info["kind"]].update(updates=1, derived=int(info["derived"]), body_bytes=len(raw))
        trace.append(dict(info, index=update["index"], request_overhead_bytes=request-len(raw),
                          response_bytes=response, export_to_ack_ms=update.get("export_to_ack_ms")))
    return dict(body_by_kind=groups, trace=trace)
