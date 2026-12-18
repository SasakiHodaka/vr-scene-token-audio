"""Incrementally reduce appended Unity observations into the canonical packet.

`unity_observation_pipeline.produce` remains the reference implementation. This
builder applies only new events with the same ObservationTokenBuilder reducer.
"""
import copy
import math

from unity_observation_pipeline import ObservationTokenBuilder, TOKEN


class IncrementalObservationPacket:
    def __init__(self, history_limit=None):
        if history_limit is not None and (type(history_limit) is not int or history_limit < 1):
            raise ValueError("history_limit must be a positive integer or None")
        self.history_limit = history_limit
        self.builder = None
        self.metadata = None
        self.tokens = []
        self._events_by_frame = []
        self._last_sequence = 0
        self._last_time = None
        self._session_keys = None

    def _store_frame(self, token, events):
        self.tokens.append(token)
        self._events_by_frame.append(events)
        if self.history_limit is not None and len(self.tokens) > self.history_limit:
            del self.tokens[:-self.history_limit]
            del self._events_by_frame[:-self.history_limit]

    def append(self, records):
        """Apply a contiguous suffix; callers must provide only unseen records."""
        if not records:
            return {"schema": TOKEN, "metadata": self.metadata, "tokens": self.tokens}
        for record in records:
            if self.builder is None:
                if record["sequence"] != 1 or record["kind"] != "session_start":
                    raise ValueError("Incremental packet must begin with session_start sequence 1")
                self.builder = ObservationTokenBuilder(record, {})
                self.metadata = self.builder.meta
                self._session_keys = tuple(record[k] for k in
                                           ("session_id", "clock_id", "coordinate_frame", "execution_mode"))
            if (record["sequence"] != self._last_sequence + 1
                    or tuple(record[k] for k in
                             ("session_id", "clock_id", "coordinate_frame", "execution_mode")) != self._session_keys
                    or (self._last_time is not None and record["observed_at_s"] < self._last_time)):
                raise ValueError("Incremental observation suffix is out of sequence or changes session")
            index = math.ceil(record["observed_at_s"])
            if not self.tokens:
                for frame_index in range(index + 1):
                    events = [record] if frame_index == index else []
                    token = self.builder.frame(frame_index, [copy.deepcopy(e) for e in events])
                    self._store_frame(token, list(events))
            elif index < self.tokens[-1]["index"]:
                raise ValueError("Incremental observation would rewrite an earlier time frame")
            elif index == self.tokens[-1]["index"]:
                token = self.builder.frame(index, [copy.deepcopy(record)])
                self._events_by_frame[-1].append(copy.deepcopy(record))
                token["events"] = copy.deepcopy(self._events_by_frame[-1])
                self.tokens[-1] = token
            else:
                while self.tokens[-1]["index"] < index:
                    frame_index = self.tokens[-1]["index"] + 1
                    events = [record] if frame_index == index else []
                    token = self.builder.frame(frame_index, [copy.deepcopy(e) for e in events])
                    self._store_frame(token, list(copy.deepcopy(events)))
            self._last_sequence = record["sequence"]
            self._last_time = record["observed_at_s"]
        return {"schema": TOKEN, "metadata": self.metadata, "tokens": self.tokens}
