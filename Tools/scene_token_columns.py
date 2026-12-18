"""Lossless positional encoding for observation rows in preview messages."""
from hashlib import sha256

from scene_token_collaboration import SCHEMA as FULL
from scene_token_window_delta import SCHEMA as DELTA
from unity_observation_pipeline import encode

SCHEMA = "scene-token-observation-columns/1"
# Wire order is immutable for version 1. Unknown fields travel in the final map.
COLUMNS = tuple("""schema session_id clock_id coordinate_frame execution_mode event_id
sequence source observed_at_s known kind action actor_id distance_m evidence_note
has_position listener_id object_id occlusion occlusion_known position process_id
process_state relation_id relation_kind source_event_id subject_id target_id utterance_id""".split())
KEYS = frozenset(COLUMNS)


def pack(row):
    mask = sum(1 << i for i, key in enumerate(COLUMNS) if key in row)
    return [mask, *(row[key] for key in COLUMNS if key in row),
            {k: v for k, v in row.items() if k not in KEYS}]


def unpack(row):
    if not isinstance(row, list) or len(row) < 2:
        raise ValueError("Invalid observation")
    mask, extra = row[0], row[-1]
    if (type(mask) is not int or not 0 <= mask < 1 << len(COLUMNS)
            or mask.bit_count() != len(row)-2 or not isinstance(extra, dict) or KEYS.intersection(extra)):
        raise ValueError("Invalid observation columns")
    values = iter(row[1:-1])
    return {**extra, **{k: next(values) for i, k in enumerate(COLUMNS) if mask & (1 << i)}}


def transform(message, convert):
    result = dict(message)
    if message["schema"] == FULL:
        events = result
        evidence = result["metadata"] = dict(message["metadata"])
    elif message["schema"] == DELTA:
        events = evidence = result["window"] = dict(message["window"])
    else:
        raise ValueError("Unexpected inner schema")
    if not isinstance(events["events"], list) or not isinstance(evidence["evidence"], dict):
        raise ValueError("Invalid observation collections")
    events["events"] = [convert(row) for row in events["events"]]
    evidence["evidence"] = {key: convert(row) for key, row in evidence["evidence"].items()}
    return result


def wire(message, enabled, limit):
    plain = encode(message)
    if not enabled or len(plain) > limit:
        return plain
    compact = encode(dict(schema=SCHEMA, sha256=sha256(plain).hexdigest(), body=transform(message, pack)))
    return compact if len(compact) < len(plain) else plain


def restore(envelope, limit):
    if envelope.get("schema") != SCHEMA:
        raise ValueError("Unexpected envelope")
    message = transform(envelope["body"], unpack)
    plain = encode(message)
    if len(plain) > limit or sha256(plain).hexdigest() != envelope["sha256"]:
        raise ValueError("Observation size or digest mismatch")
    return message
