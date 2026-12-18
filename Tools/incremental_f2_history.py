"""Incremental F2 history and speech-context projection for appended observations."""
from collections import deque
from copy import deepcopy
from hashlib import sha256

from unity_observation_pipeline import normalize_target_id


F2_ORDER_TAIL = 256


class IncrementalF2History:
    """Maintain the fields currently produced by F2 composition without replaying rows."""

    def __init__(self, tail_limit=F2_ORDER_TAIL):
        if type(tail_limit) is not int or tail_limit < 1:
            raise ValueError("F2 operation tail limit must be a positive integer")
        self.tail_limit = tail_limit
        self.sequence = 0
        self.identity = None
        self.target_order = {}
        self.action_counts = {}
        self.grabs_by_part = {}
        self.failure_counts = {}
        self.held_parts = {}
        self.rejections = deque()
        self.recent_operations = deque(maxlen=self.tail_limit)
        self.history_complete = True
        self.event_chain = bytes(32)

    def append(self, records, packet):
        """Apply each unseen row once and return the current F2 /2 payload."""
        for row in records:
            if row["sequence"] != self.sequence + 1:
                raise ValueError("F2 history suffix is not contiguous")
            identity = tuple(row[k] for k in ("session_id", "clock_id", "coordinate_frame"))
            if self.identity is None:
                self.identity = identity
            elif identity != self.identity:
                raise ValueError("F2 history cannot cross session or coordinate identity")

            now = row["observed_at_s"]
            while self.rejections and now - self.rejections[0]["at_s"] > 5.0:
                self.rejections.popleft()
            while self.recent_operations and now - self.recent_operations[0]["observed_at_s"] > 5.0:
                self.recent_operations.popleft()

            part = row.get("object_id")
            action = row.get("action")
            self.event_chain = sha256(self.event_chain + row["event_id"].encode("utf-8") + b"\0").digest()
            if row["kind"] == "operation" and part:
                spine = self.target_order.setdefault(part, deque(maxlen=self.tail_limit))
                target_id = normalize_target_id(row.get("target_id"))
                spine.append((target_id, row["event_id"], row["sequence"]))
                counts = self.action_counts.setdefault(part, {})
                counts[action] = counts.get(action, 0) + 1
                if action in ("grab", "grasp"):
                    self.grabs_by_part[part] = self.grabs_by_part.get(part, 0) + 1
                if action == "attach":
                    for rejection in self.rejections:
                        if rejection["part"] == part and now >= rejection["at_s"]:
                            rejection["resolved"] = True

            if row.get("known") is not True or row["kind"] == "gap":
                self.held_parts.clear()
                self.history_complete = False
            else:
                if row["kind"] == "operation" and part:
                    if action == "grab":
                        self.held_parts[part] = row["event_id"]
                    elif action in ("release", "attach", "detach"):
                        self.held_parts.pop(part, None)
                if action == "attachment_rejected" and part:
                    self.failure_counts[part] = self.failure_counts.get(part, 0) + 1
                    self.rejections.append({"part": part, "target_id": normalize_target_id(row.get("target_id")),
                                            "event_id": row["event_id"], "at_s": now,
                                            "resolved": False})
                if row["kind"] == "operation" and part:
                    self.recent_operations.append(row)
            self.sequence = row["sequence"]

        if not packet or not packet.get("tokens"):
            raise ValueError("F2 history requires the current observation packet")
        latest = packet["tokens"][-1]
        metadata = packet["metadata"]
        snapshot = latest["snapshot"]
        source_version = {"session_id": metadata["session_id"],
                          "clock_id": metadata["clock_id"],
                          "at": latest["index"],
                          "sequence": snapshot["last_sequence"]}
        now = latest["at_s"]
        recent_rejections = [row for row in self.rejections
                             if not row["resolved"] and 0 <= now - row["at_s"] <= 5.0]
        recent_operations = [row for row in self.recent_operations
                             if 0 <= now - row["observed_at_s"] <= 5.0]
        latest_operation = (max(recent_operations, key=lambda row: row["observed_at_s"])
                            if recent_operations else None)
        current = (latest_operation if latest_operation and latest_operation["action"] in
                   ("grab", "move", "rotate", "attach") else None)
        failure_parts = {row["part"] for row in recent_rejections}
        failure = (max(recent_rejections, key=lambda row: row["at_s"])
                   if len(failure_parts) == 1 else None)
        latest_rejection = recent_rejections[-1] if recent_rejections else None
        target_order = {}
        if self.history_complete and not snapshot["observation_gap"]:
            for part, events in self.target_order.items():
                if events and any(isinstance(row[0], str) and row[0].strip()
                                  and row[0] not in ("unknown", "not_applicable") for row in events):
                    target_order[part] = {
                        "targets": [row[0] for row in events],
                        "evidence_ids": sorted(row[1] for row in events),
                        "range": [events[0][2], events[-1][2]]}
        operation_counts = None
        if self.history_complete:
            operation_counts = {
                "action_counts_by_part": deepcopy(self.action_counts),
                "grabs_by_part": dict(self.grabs_by_part),
                "failure_counts": dict(self.failure_counts),
                "coverage": {"scope": "complete_session", "complete": True,
                             "from_sequence": 1, "through_sequence": self.sequence,
                             "event_count": self.sequence,
                             "event_chain_sha256": self.event_chain.hex()}}
        return {
            "schema": "scene-token-f2-operations/2",
            "version": source_version if target_order else None,
            "target_order": target_order,
            "target_order_scope": f"per_part_tail/{self.tail_limit}",
            "operation_counts": operation_counts,
            "speech_context": {"held_parts": dict(self.held_parts),
                               "latest_rejection": (self._public_rejection(latest_rejection)
                                                    if latest_rejection else None),
                               "recent_rejections": [self._public_rejection(row)
                                                     for row in recent_rejections]},
            "speech_summary": {
                "schema": "scene-token-speech-summary/1",
                "current_target": ({"part": current["object_id"], "event_id": current["event_id"],
                                    "at_s": current["observed_at_s"]} if current else None),
                "held_parts": [{"part": part, "event_id": event_id}
                               for part, event_id in self.held_parts.items()],
                "recent_rejections": ([self._public_rejection(failure)] if failure else []),
                "failure_ambiguous": len(failure_parts) > 1}}

    def to_checkpoint(self):
        """Return a JSON-safe reducer snapshot for restart/recovery."""
        return {
            "schema": "scene-token-f2-checkpoint/1",
            "tail_limit": self.tail_limit,
            "sequence": self.sequence,
            "identity": list(self.identity) if self.identity is not None else None,
            "target_order": {part: list(events) for part, events in self.target_order.items()},
            "action_counts": deepcopy(self.action_counts),
            "grabs_by_part": dict(self.grabs_by_part),
            "failure_counts": dict(self.failure_counts),
            "held_parts": dict(self.held_parts),
            "rejections": deepcopy(list(self.rejections)),
            "recent_operations": deepcopy(list(self.recent_operations)),
            "history_complete": self.history_complete,
            "event_chain_sha256": self.event_chain.hex(),
        }

    @classmethod
    def from_checkpoint(cls, checkpoint):
        """Restore a reducer snapshot and reject malformed or incompatible state."""
        required = {"schema", "tail_limit", "sequence", "identity", "target_order", "action_counts",
                    "grabs_by_part", "failure_counts", "held_parts", "rejections",
                    "recent_operations", "history_complete", "event_chain_sha256"}
        if not isinstance(checkpoint, dict) or set(checkpoint) != required:
            raise ValueError("invalid F2 checkpoint fields")
        sequence = checkpoint["sequence"]
        tail_limit = checkpoint["tail_limit"]
        identity = checkpoint["identity"]
        if (checkpoint["schema"] != "scene-token-f2-checkpoint/1"
                or type(tail_limit) is not int or tail_limit < 1
                or type(sequence) is not int or sequence < 0
                or (identity is not None and (not isinstance(identity, list) or len(identity) != 3
                    or not all(isinstance(value, str) for value in identity)))
                or ((sequence == 0) != (identity is None))
                or type(checkpoint["history_complete"]) is not bool):
            raise ValueError("invalid F2 checkpoint identity or sequence")
        try:
            chain = bytes.fromhex(checkpoint["event_chain_sha256"])
        except (TypeError, ValueError) as exc:
            raise ValueError("invalid F2 checkpoint digest") from exc
        if len(chain) != 32:
            raise ValueError("invalid F2 checkpoint digest")
        if not all(isinstance(checkpoint[key], dict) for key in
                   ("target_order", "action_counts", "grabs_by_part", "failure_counts", "held_parts")):
            raise ValueError("invalid F2 checkpoint maps")
        if not isinstance(checkpoint["rejections"], list) or not isinstance(checkpoint["recent_operations"], list):
            raise ValueError("invalid F2 checkpoint recent-event lists")
        if len(checkpoint["recent_operations"]) > tail_limit:
            raise ValueError("F2 checkpoint recent operation window exceeds its limit")

        restored = cls(tail_limit)
        restored.sequence = sequence
        restored.identity = tuple(identity) if identity is not None else None
        restored.target_order = {}
        for part, events in checkpoint["target_order"].items():
            if not isinstance(part, str) or not isinstance(events, list) or len(events) > tail_limit:
                raise ValueError("invalid F2 checkpoint target tail")
            copied = [tuple(event) for event in events]
            if any(len(event) != 3 or type(event[2]) is not int or event[2] > sequence for event in copied):
                raise ValueError("invalid F2 checkpoint target entry")
            if any(copied[i][2] >= copied[i + 1][2] for i in range(len(copied) - 1)):
                raise ValueError("F2 checkpoint target tail is not ordered")
            copied = [(normalize_target_id(event[0]), event[1], event[2]) for event in copied]
            restored.target_order[part] = deque(copied, maxlen=tail_limit)
        restored.action_counts = deepcopy(checkpoint["action_counts"])
        restored.grabs_by_part = dict(checkpoint["grabs_by_part"])
        restored.failure_counts = dict(checkpoint["failure_counts"])
        restored.held_parts = dict(checkpoint["held_parts"])
        restored_rejections = deepcopy(checkpoint["rejections"])
        for rejection in restored_rejections:
            if isinstance(rejection, dict) and "target_id" in rejection:
                rejection["target_id"] = normalize_target_id(rejection["target_id"])
        restored.rejections = deque(restored_rejections)
        restored_operations = deepcopy(checkpoint["recent_operations"])
        for operation in restored_operations:
            if isinstance(operation, dict) and "target_id" in operation:
                operation["target_id"] = normalize_target_id(operation["target_id"])
        restored.recent_operations = deque(restored_operations, maxlen=tail_limit)
        restored.history_complete = checkpoint["history_complete"]
        restored.event_chain = chain
        return restored

    @staticmethod
    def _public_rejection(row):
        return {"part": row["part"], "target_id": normalize_target_id(row.get("target_id")),
                "event_id": row["event_id"], "at_s": row["at_s"]}


def reference_operation_counts(records):
    """Build complete-session counters using the same chain contract for parity tests."""
    actions = {}
    grabs = {}
    failures = {}
    chain = bytes(32)
    complete = True
    for row in records:
        chain = sha256(chain + row["event_id"].encode("utf-8") + b"\0").digest()
        if row.get("known") is not True or row["kind"] == "gap":
            complete = False
        part, action = row.get("object_id"), row.get("action")
        if row["kind"] == "operation" and part:
            counts = actions.setdefault(part, {})
            counts[action] = counts.get(action, 0) + 1
            if action in ("grab", "grasp"):
                grabs[part] = grabs.get(part, 0) + 1
        if action == "attachment_rejected" and part and row.get("known") is True:
            failures[part] = failures.get(part, 0) + 1
    if not complete:
        return None
    return {"action_counts_by_part": actions, "grabs_by_part": grabs,
            "failure_counts": failures,
            "coverage": {"scope": "complete_session", "complete": True,
                         "from_sequence": 1, "through_sequence": len(records),
                         "event_count": len(records), "event_chain_sha256": chain.hex()}}
