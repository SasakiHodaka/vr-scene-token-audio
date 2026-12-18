"""Independent JSON-lines receiver for complete pc_support_loop.capture snapshots."""
import json
import math
import sys
import argparse
import os
import tempfile
from copy import deepcopy
from scene_token_integrated import from_pc_support, restore_integrated_view, validate_integrated


def _view_diff(previous, current):
    if isinstance(previous, dict) and isinstance(current, dict):
        sets, removes, merges = {}, [], {}
        for key in previous.keys() - current.keys():
            removes.append(key)
        for key, value in current.items():
            if key not in previous:
                sets[key] = deepcopy(value)
            elif previous[key] != value:
                nested = _view_diff(previous[key], value)
                if nested is not None:
                    merges[key] = nested
        if not sets and not removes and not merges:
            return None
        return {"kind":"object", "set":sets, "remove":sorted(removes), "merge":merges}
    if (isinstance(previous, list) and isinstance(current, list)
            and all(isinstance(row, dict) and isinstance(row.get("name"), str) for row in previous + current)
            and len({row["name"] for row in previous}) == len(previous)
            and len({row["name"] for row in current}) == len(current)):
        old = {row["name"]:row for row in previous}
        new = {row["name"]:row for row in current}
        upsert = [deepcopy(row) for row in current if old.get(row["name"]) != row]
        remove = sorted(old.keys() - new.keys())
        if not upsert and not remove:
            return None
        return {"kind":"keyed_list", "key":"name", "order":[row["name"] for row in current],
                "upsert":upsert, "remove":remove}
    if previous == current:
        return None
    return {"kind":"replace", "value":deepcopy(current)}


def make_expert_view_delta(previous, current):
    if (previous.get("schema") != "scene-token-expert-view/1"
            or current.get("schema") != "scene-token-expert-view/1"
            or previous.get("session_id") != current.get("session_id")
            or previous.get("version") == current.get("version")):
        raise ValueError("expert view delta requires advancing views in the same session")
    return {"schema":"scene-token-expert-view-delta/1",
            "session_id":current["session_id"], "base_version":previous["version"],
            "version":current["version"], "sequence":current["sequence"],
            "changes":_view_diff(previous, current)}


def _apply_view_diff(previous, change):
    kind = change.get("kind")
    if kind == "replace":
        return deepcopy(change["value"])
    if kind == "object":
        if not isinstance(previous, dict):
            raise ValueError("expert view object patch has no object base")
        result = deepcopy(previous)
        for key in change["remove"]:
            result.pop(key, None)
        result.update(deepcopy(change["set"]))
        for key, nested in change["merge"].items():
            result[key] = _apply_view_diff(result[key], nested)
        return result
    if kind == "keyed_list" and change.get("key") == "name":
        if not isinstance(previous, list):
            raise ValueError("expert view keyed-list patch has no list base")
        rows = {row["name"]:deepcopy(row) for row in previous}
        for key in change["remove"]:
            rows.pop(key, None)
        for row in change["upsert"]:
            rows[row["name"]] = deepcopy(row)
        order = change.get("order")
        if not isinstance(order, list) or set(order) != set(rows):
            raise ValueError("expert view keyed-list order is inconsistent")
        return [rows[key] for key in order]
    raise ValueError("invalid expert view patch")


def apply_expert_view_delta(previous, delta):
    if (not isinstance(delta, dict) or delta.get("schema") != "scene-token-expert-view-delta/1"
            or previous.get("schema") != "scene-token-expert-view/1"
            or delta.get("session_id") != previous.get("session_id")
            or delta.get("base_version") != previous.get("version")):
        raise ValueError("expert view delta base does not match")
    result = _apply_view_diff(previous, delta["changes"])
    if (result.get("session_id") != delta["session_id"]
            or result.get("version") != delta.get("version")
            or result.get("sequence") != delta.get("sequence")):
        raise ValueError("expert view delta result metadata is inconsistent")
    return result


def expert_display(token):
    """Project the integrated wire token into the live expert canvas DTO."""
    validate_integrated(token)
    restored = restore_integrated_view(token)
    state_tag = restored["state"]
    state = state_tag.get("value") if state_tag.get("status") == "observed" else None
    scene_tag = state.get("scene", {}) if isinstance(state, dict) else {}
    scene = scene_tag.get("value") if scene_tag.get("status") == "observed" else None
    attachments_tag = state.get("attachments", {}) if isinstance(state, dict) else {}
    rotations_tag = state.get("rotation", {}) if isinstance(state, dict) else {}
    attachments = (attachments_tag.get("value", {})
                   if attachments_tag.get("status") == "observed" else {})
    rotations = (rotations_tag.get("value", {})
                 if rotations_tag.get("status") == "observed" else {})
    points = []
    for point in scene.get("points", []) if isinstance(scene, dict) else []:
        if not isinstance(point, dict) or not isinstance(point.get("name"), str):
            continue
        xyz = point.get("xyz")
        if (not isinstance(xyz, list) or len(xyz) != 3
                or any(type(value) not in (int, float) or not math.isfinite(value) for value in xyz)):
            continue
        points.append({"name": point["name"], "xyz": list(xyz)})
    held_tag = token["layers"]["situation_dependent"]["speech"]
    held = {}
    if held_tag.get("status") == "observed":
        context = held_tag.get("value", {}).get("speech_context", {})
        if isinstance(context, dict) and isinstance(context.get("held_parts"), dict):
            held = context["held_parts"]
    attached = {}
    for part, rows in attachments.items():
        row = rows[0] if isinstance(rows, list) and rows else rows
        if isinstance(row, dict) and row.get("attached") is True:
            attached[part] = {"attached": True, "target_id": row.get("target_id", "")}
    rotation = {}
    for part, rows in rotations.items():
        row = rows[0] if isinstance(rows, list) and rows else rows
        if isinstance(row, dict) and all(type(row.get(axis)) in (int, float) for axis in "xyzw"):
            rotation[part] = [dict(row)]
    event_tag = token["layers"]["history_summary"]["latest_event"]
    event = event_tag.get("value", {}) if event_tag.get("status") == "observed" else {}
    process_rows = scene.get("processes", []) if isinstance(scene, dict) else []
    process_projection = restored["processes"]
    process_value = (process_projection.get("value", {})
                     if process_projection.get("status") == "observed" else {})
    assembly_progress = (process_value.get("derived_assembly_progress", {"status":"not_acquired"})
                         if isinstance(process_value, dict) else {"status":"not_acquired"})
    coordinate = token["identity"]["coordinate_frame"]
    coordinate_frame = coordinate.get("value") if coordinate.get("status") == "observed" else "unknown"
    gap = token["transport"]["observation_gap"]
    return {
        "schema": "scene-token-expert-view/1",
        "session_id": token["identity"]["session_id"],
        "version": token["identity"]["token_id"],
        "sequence": token["identity"]["sequence"],
        "at_s": token["identity"]["observed_at_s"],
        "coordinate_frame": coordinate_frame,
        "scene": {"status": "observed" if scene is not None else state_tag.get("status", "unknown"),
                  "points": points,
                  "processes": process_rows,
                  "gap": gap.get("value") if gap.get("status") == "observed" else None,
                  "withheld": scene.get("withheld", 0) if isinstance(scene, dict) else None},
        "rotation": rotation,
        "attachments": attached,
        "tracking": {},
        "held_parts": sorted(held),
        "event": event,
        "operation_order": restored["operation_order"],
        "operation_order_scope": restored["operation_order_scope"],
        "process_state": process_projection,
        "future_work": restored["forecast"],
        "assembly_progress": assembly_progress,
        "assembly_catalog": restored["catalog"],
        "assembly_definition_ref": deepcopy(token["extensions"].get(
            "assembly_definition_ref", {"status":"not_acquired"})),
        "transport": restored["transport"],
    }


def unity_document(token, state):
    parts = []
    f2 = token.get('f2', {})
    speech_context = f2.get('speech_context', {})
    held_parts = speech_context.get('held_parts', {})
    for name, xyz in state['positions'].items():
        rotation = state['rotation'].get(name)
        parts.append(dict(id=name, x=xyz[0], y=xyz[1], z=xyz[2],
                          has_rotation=rotation is not None, rotation=rotation or dict(x=0,y=0,z=0,w=1),
                          attached=name in state['attached'], target=state['attached'].get(name, ''),
                          held=name in held_parts))
    data = dict(schema='pc-receiver-unity/2', session_id=token['session_id'],
                sequence=token['sequence'], version=token['version'], parts=parts,
                operation_target_order=[dict(id=part, targets=value['targets'],
                                             evidence_ids=value['evidence_ids'])
                                        for part, value in f2.get('target_order', {}).items()],
                speech_context=dict(held_parts=[dict(id=part, event_id=eid)
                                                for part, eid in held_parts.items()],
                                    latest_rejection=speech_context.get('latest_rejection'),
                                    recent_rejections=speech_context.get('recent_rejections', [])),
                speech_summary=f2.get('speech_summary'),
                observed_process_states=deepcopy(token.get("scene", {}).get("processes", [])),
                assembly_definition_ref=deepcopy(token.get("assembly_definition_ref")),
                assembly_progress=deepcopy(token.get("assembly_progress")))
    return data


def write_unity(path, token, state):
    data = unity_document(token, state)
    folder = os.path.dirname(os.path.abspath(path))
    fd, temporary = tempfile.mkstemp(prefix='.receiver-', dir=folder)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, ensure_ascii=False, allow_nan=False)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_integrated(path, token):
    """Write the shared four-layer projection while retaining the source wire format."""
    data = from_pc_support(token)
    folder = os.path.dirname(os.path.abspath(path))
    fd, temporary = tempfile.mkstemp(prefix='.integrated-token-', dir=folder)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def restore(token):
    if token.get("valid") is not True:
        raise ValueError("unavailable observations")
    positions = {}
    for point in token["scene"]["points"]:
        xyz = point["xyz"]
        if point["name"] in positions or len(xyz) != 3 or not all(
                type(v) in (int, float) and math.isfinite(v) for v in xyz):
            raise ValueError("invalid pose")
        positions[point["name"]] = xyz
    rotation = {p:v[0] for p,v in token["rotation"].items()}
    for q in rotation.values():
        if not isinstance(q, dict) or any(type(q[k]) not in (int,float) or not math.isfinite(q[k]) for k in "xyzw"):
            raise ValueError("invalid rotation")
    attached = {p:v[0]["target_id"] for p,v in token["attachments"].items() if v[0]["attached"]}
    return dict(positions=positions, rotation=rotation, attached=attached)


class Receiver:
    def __init__(self, strict_history=False):
        self.strict_history = strict_history
        self.token = None
        self.delivery = None
        self.state = None

    def checkpoint(self):
        token = self.token or {}
        return dict(received=self.delivery or 0,session_id=token.get("session_id"),version=token.get("version"))

    def receive(self, token):
        delivery = None
        if isinstance(token, dict) and token.get("schema") == "pc-delivery/1":
            delivery = token.get("number")
            if type(delivery) is not int or delivery < 1:
                raise ValueError("invalid delivery number")
            token = token["snapshot"]
        if not isinstance(token, dict) or token.get('schema') != 'pc-support/1':
            raise ValueError('invalid schema')
        if type(token.get('sequence')) is not int or token['sequence'] < 1:
            raise ValueError('invalid sequence')
        for key in ('session_id', 'clock_id', 'coordinate_frame', 'version'):
            if not isinstance(token.get(key), str) or not token[key]:
                raise ValueError('invalid identity')
        if type(token.get("at_s")) not in (int,float) or not math.isfinite(token["at_s"]):
            raise ValueError("invalid time")
        previous = self.token
        if previous:
            if (delivery is None) != (self.delivery is None):
                raise ValueError("changed delivery mode")
            if delivery is not None and delivery <= self.delivery:
                raise ValueError("duplicate or reordered delivery")
            if any(token[k] != previous[k] for k in ('session_id', 'clock_id', 'coordinate_frame')):
                raise ValueError('different trial')
            if token['sequence'] <= previous['sequence']:
                raise ValueError('duplicate or reordered')
            if token["at_s"] < previous["at_s"]:
                raise ValueError("time regression")
        missing = token["sequence"] - previous["sequence"] - 1 if previous else 0
        state = restore(token)
        lost = None if delivery is None else delivery - (self.delivery or 0) - 1
        if self.strict_history and lost != 0:
            raise ValueError("non-contiguous delivery, replay required")
        self.delivery = delivery
        self.token = {k:token[k] for k in ("session_id","clock_id","coordinate_frame","at_s","sequence","version")}
        self.state = state
        return {'sequence': token['sequence'], 'version': token['version'],
                'skipped_observations': missing, 'missing_deliveries': lost,
                'resynchronized': bool(lost), 'state': state}


def main():
    parser = argparse.ArgumentParser()
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--unity-out')
    output.add_argument('--integrated-out', help='write scene-token-integrated/1 projection instead of Unity DTO')
    parser.add_argument("--strict-history", action="store_true")
    args = parser.parse_args()
    receiver = Receiver(strict_history=args.strict_history)
    for line in sys.stdin:
        previous = (receiver.token, receiver.delivery, receiver.state)
        try:
            message = json.loads(line)
            if message == {"schema":"pc-checkpoint/1"}:
                print(json.dumps(receiver.checkpoint(),separators=(',', ':')),flush=True)
                continue
            result = receiver.receive(message)
            if args.unity_out:
                token = message['snapshot'] if message.get('schema') == 'pc-delivery/1' else message
                write_unity(args.unity_out, token, result['state'])
            elif args.integrated_out:
                token = message['snapshot'] if message.get('schema') == 'pc-delivery/1' else message
                write_integrated(args.integrated_out, token)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError, OSError) as exc:
            receiver.token, receiver.delivery, receiver.state = previous
            result = {'error': str(exc)}
        print(json.dumps(result, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    main()
