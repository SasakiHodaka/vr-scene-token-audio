"""Compact evidence roots and a fail-closed, session-scoped local evidence cache."""
from hashlib import sha256
import json


def normalize_event(event):
    if event.get("known") is not True:
        raise ValueError("Evidence roots must be explicitly observed")
    event_id = event.get("event_id")
    action = event.get("action") or event.get("kind")
    part = event.get("part") or event.get("object_id")
    at_s = event.get("at_s", event.get("observed_at_s"))
    if not isinstance(event_id, str) or not event_id or not isinstance(action, str) or not action:
        raise ValueError("Evidence root needs an event ID and observed action")
    if not isinstance(part, str) or not part:
        raise ValueError("Evidence root needs an observed target part")
    if type(at_s) not in (int, float):
        raise ValueError("Evidence root needs an observed timestamp")
    root = {"event_id": event_id, "action": action, "part": part, "at_s": at_s}
    target_id = event.get("target_id")
    if isinstance(target_id, str) and target_id:
        root["target_id"] = target_id
    sequence = event.get("sequence")
    if type(sequence) is int:
        root["sequence"] = sequence
    return root


def root_digest(root):
    packed = json.dumps(root, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(packed.encode("utf-8")).hexdigest()


def evidence_package(answer, event, mode):
    """Encode one resolved target as a reference, inline root, or cache reference."""
    part = answer.get("part") if answer else None
    evidence_ids = answer.get("evidence_ids", []) if answer else []
    if not evidence_ids:
        return {"part": part, "basis": answer.get("basis", "abstain") if answer else "abstain",
                "evidence": None}
    if len(evidence_ids) != 1 or event is None:
        raise ValueError("Expected one resolvable observed root")
    root = normalize_event(event)
    if root["event_id"] != evidence_ids[0] or root["part"] != part:
        raise ValueError("Evidence root does not support the selected target")
    common = {"part": part, "basis": answer["basis"]}
    if mode == "reference":
        return {**common, "evidence_ref": root["event_id"]}
    if mode == "self-contained":
        return {**common, "evidence_root": root}
    if mode == "cache":
        return {**common, "evidence_ref": root["event_id"], "root_sha256": root_digest(root)}
    raise ValueError("Unknown evidence mode")


class EvidenceCache:
    """Session-isolated root cache. Reorder is supported; conflicts and stale roots fail closed."""
    def __init__(self):
        self._entries = {}
        self._conflicts = set()

    def put(self, session_id, event):
        if not isinstance(session_id, str) or not session_id:
            raise ValueError("Session ID is required")
        root = normalize_event(event)
        key = (session_id, root["event_id"])
        digest = root_digest(root)
        if key in self._conflicts:
            return "conflict"
        current = self._entries.get(key)
        if current and current["digest"] != digest:
            self._entries.pop(key, None)
            self._conflicts.add(key)
            return "conflict"
        self._entries[key] = {"root": root, "digest": digest}
        return "duplicate" if current else "stored"

    def replace_verified(self, session_id, event):
        """Replace a cache entry only after its authoritative source supplied the root."""
        root = normalize_event(event)
        key = (session_id, root["event_id"])
        self._entries.pop(key, None)
        self._conflicts.discard(key)
        return self.put(session_id, dict(event))

    def get(self, session_id, event_id, *, now_s, max_age_s=5.0, expected_digest=None):
        key = (session_id, event_id)
        if key in self._conflicts:
            return {"status": "conflict", "root": None}
        entry = self._entries.get(key)
        if entry is None:
            return {"status": "miss", "root": None}
        root = entry["root"]
        age = now_s - root["at_s"]
        if age < 0:
            return {"status": "future", "root": None}
        if age > max_age_s:
            return {"status": "expired", "root": None}
        if expected_digest is not None and expected_digest != entry["digest"]:
            return {"status": "stale", "root": None}
        return {"status": "hit", "root": dict(root)}
