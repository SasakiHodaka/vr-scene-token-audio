"""Delta and checkpoint adapters for scene-token-integrated/1 snapshots."""
from copy import deepcopy

from scene_token_integrated import apply_checkpoint_view, validate_integrated


DELTA_SCHEMA = "scene-token-integrated-delta/1"


def make_integrated_delta(previous, current):
    validate_integrated(previous)
    validate_integrated(current)
    old_id, new_id = previous["identity"], current["identity"]
    if old_id["session_id"] != new_id["session_id"]:
        raise ValueError("delta cannot cross sessions")
    if new_id["sequence"] <= old_id["sequence"]:
        raise ValueError("delta sequence must advance")
    changes = {}
    for layer_name, new_layer in current["layers"].items():
        old_layer = previous["layers"][layer_name]
        set_fields = {key:deepcopy(value) for key, value in new_layer.items()
                      if old_layer.get(key) != value}
        remove_fields = [key for key in old_layer if key not in new_layer]
        if set_fields or remove_fields:
            changes[layer_name] = {"set":set_fields,"remove":sorted(remove_fields)}
    transport = deepcopy(current["transport"])
    transport.update(mode="delta", based_on_token_id={"status":"observed","value":old_id["token_id"]},
                     update_sequence={"status":"observed","value":new_id["sequence"]})
    return {"schema":DELTA_SCHEMA,"session_id":new_id["session_id"],
            "based_on_token_id":old_id["token_id"],"identity":deepcopy(new_id),
            "changes":changes,"transport":transport,
            "extensions":deepcopy(current["extensions"])}


def apply_integrated_delta(previous, delta):
    validate_integrated(previous)
    if not isinstance(delta, dict) or delta.get("schema") != DELTA_SCHEMA:
        raise ValueError("unsupported integrated delta")
    if set(delta) != {"schema","session_id","based_on_token_id","identity","changes","transport","extensions"}:
        raise ValueError("invalid integrated delta envelope")
    old_id = previous["identity"]
    new_id = delta["identity"]
    if delta["session_id"] != old_id["session_id"] or new_id.get("session_id") != old_id["session_id"]:
        raise ValueError("delta belongs to another session")
    if delta["based_on_token_id"] != old_id["token_id"]:
        raise ValueError("delta base token does not match receiver state")
    if type(new_id.get("sequence")) is not int or new_id["sequence"] <= old_id["sequence"]:
        raise ValueError("delta sequence is stale or invalid")
    if delta["transport"].get("mode") != "delta":
        raise ValueError("delta transport mode is invalid")
    base_ref = delta["transport"].get("based_on_token_id", {})
    update_seq = delta["transport"].get("update_sequence", {})
    if (base_ref.get("status") != "observed" or base_ref.get("value") != old_id["token_id"]
            or update_seq.get("status") != "observed" or update_seq.get("value") != new_id["sequence"]):
        raise ValueError("delta transport metadata is inconsistent")
    changes = delta["changes"]
    if not isinstance(changes, dict) or set(changes) - set(previous["layers"]):
        raise ValueError("delta contains an unknown layer")
    result = deepcopy(previous)
    for layer_name, change in changes.items():
        if not isinstance(change, dict) or set(change) != {"set","remove"}:
            raise ValueError("invalid layer change")
        if not isinstance(change["set"], dict) or not isinstance(change["remove"], list):
            raise ValueError("invalid layer patch")
        layer = result["layers"][layer_name]
        for key in change["remove"]:
            if not isinstance(key, str):
                raise ValueError("invalid removed layer key")
            layer.pop(key, None)
        layer.update(deepcopy(change["set"]))
    result.update(identity=deepcopy(new_id), transport=deepcopy(delta["transport"]),
                  extensions=deepcopy(delta["extensions"]))
    return validate_integrated(result)


def make_integrated_checkpoint_document(token, source_events, *, tail_limit=256):
    validate_integrated(token)
    if type(tail_limit) is not int or tail_limit < 1:
        raise ValueError("checkpoint tail limit must be positive")
    if token["layers"]["base"]["state"]["status"] != "observed":
        raise ValueError("checkpoint requires an observed current state")
    sequence = token["identity"]["sequence"]
    rows = list(source_events)
    if not rows or rows[-1].get("sequence") != sequence:
        raise ValueError("checkpoint rows must end at token sequence")
    tail = rows[-tail_limit:]
    sequences = [row.get("sequence") for row in tail]
    if sequences != list(range(sequence-len(tail)+1, sequence+1)):
        raise ValueError("checkpoint source tail is incomplete")
    count_tag = token["layers"]["history_summary"]["operation_counts"]
    counts = count_tag.get("value") if count_tag.get("status") == "observed" else None
    checkpoint = {"schema":"scene-token-checkpoint/2","session_id":token["identity"]["session_id"],
                  "applied_sequence":sequence,
                  "current_state":deepcopy(token["layers"]["base"]["state"]["value"]),
                  "operation_counts":deepcopy(counts),"order_tail":deepcopy(tail)}
    return checkpoint


def make_integrated_checkpoint(token, source_events, *, tail_limit=256):
    """Return a checkpoint-enriched integrated token for local restoration."""
    return apply_checkpoint_view(
        token, make_integrated_checkpoint_document(token, source_events, tail_limit=tail_limit))
