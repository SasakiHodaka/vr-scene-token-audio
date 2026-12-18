"""Bounded receiver history and checkpoint/delta transport primitives.

Wire payload size is measured separately from Python process memory. The sender
may retain its source event log for later evidence retrieval; the receiver keeps
only a bounded exact-order tail plus compact current-state aggregates.
"""
from collections import deque


class HistoryReceiver:
    def __init__(self, session_id, *, tail_limit=256, reorder_limit=64):
        if not session_id or tail_limit < 1 or reorder_limit < 0:
            raise ValueError("invalid receiver configuration")
        self.session_id = session_id
        self.tail_limit = tail_limit
        self.reorder_limit = reorder_limit
        self.sequence = 0
        self.state = {}
        self.counts = {}
        self.tail = deque(maxlen=tail_limit)
        self.pending = {}
        self.seen = {}

    def _apply(self, event):
        part = event["part_id"]
        self.sequence = event["sequence"]
        self.state[part] = event["target_id"]
        self.counts[part] = self.counts.get(part, 0) + 1
        self.tail.append(event)
        self.seen[self.sequence] = dict(event)

    def receive_delta(self, message):
        if message.get("session_id") != self.session_id:
            return "wrong-session"
        event = message.get("event") or {}
        seq = event.get("sequence")
        if (type(seq) is not int or seq < 1 or not isinstance(event.get("event_id"), str)
                or not event["event_id"] or not isinstance(event.get("part_id"), str)
                or not event["part_id"] or not isinstance(event.get("target_id"), str)
                or not event["target_id"]):
            return "invalid"
        if seq <= self.sequence:
            return "duplicate" if self.seen.get(seq) == event else "stale-conflict"
        if seq > self.sequence + 1:
            if seq - self.sequence > self.reorder_limit or len(self.pending) >= self.reorder_limit:
                return "gap-too-large"
            previous = self.pending.get(seq)
            if previous and previous["event_id"] != event["event_id"]:
                return "conflict"
            self.pending[seq] = dict(event)
            return "buffered"
        self._apply(dict(event))
        while self.sequence + 1 in self.pending:
            self._apply(self.pending.pop(self.sequence + 1))
        return "applied"

    def apply_checkpoint(self, checkpoint):
        if checkpoint.get("session_id") != self.session_id:
            return "wrong-session"
        seq = checkpoint.get("applied_sequence")
        if type(seq) is not int or seq < self.sequence:
            return "stale-checkpoint"
        state = checkpoint.get("current_state")
        counts = checkpoint.get("operation_counts")
        tail = checkpoint.get("order_tail")
        if not isinstance(state, dict) or not isinstance(counts, dict) or not isinstance(tail, list):
            return "invalid"
        tail_sequences = [e.get("sequence") for e in tail if isinstance(e, dict)]
        if (len(tail) > self.tail_limit or len(tail_sequences) != len(tail)
                or len(tail) != min(seq, self.tail_limit)
                or tail_sequences != list(range(seq - len(tail) + 1, seq + 1))):
            return "invalid"
        self.sequence = seq
        self.state = dict(state)
        self.counts = dict(counts)
        self.tail = deque((dict(e) for e in tail), maxlen=self.tail_limit)
        self.pending = {n: e for n, e in self.pending.items() if n > seq}
        self.seen = {e["sequence"]: dict(e) for e in self.tail}
        return "applied"

    def query_order(self, start_sequence, end_sequence):
        """Return exact retained range, or None when the requested history expired."""
        if end_sequence > self.sequence or start_sequence < 1 or end_sequence < start_sequence:
            return None
        rows = [e for e in self.tail if start_sequence <= e["sequence"] <= end_sequence]
        if len(rows) != end_sequence - start_sequence + 1:
            return None
        return rows


def make_checkpoint(session_id, events, *, tail_limit=256):
    if not session_id or tail_limit < 1:
        raise ValueError("invalid checkpoint configuration")
    state, counts = {}, {}
    for index, event in enumerate(events, 1):
        if event.get("sequence") != index:
            raise ValueError("Checkpoint events must be contiguous from sequence one")
        part = event["part_id"]
        state[part] = event["target_id"]
        counts[part] = counts.get(part, 0) + 1
    return {"schema": "scene-token-checkpoint/2", "session_id": session_id,
            "applied_sequence": events[-1]["sequence"] if events else 0,
            "current_state": state, "operation_counts": counts,
            "order_tail": [dict(e) for e in events[-tail_limit:]]}
