"""Group updates that are already available. No sleeps, no cross-read buffering."""
URGENT = {"operation","speech","session_start","session_end","gap"}


def groups(frames, span_ms, preserve=False):
    if not 0 < span_ms <= 100:
        raise ValueError("Expected span within (0,100] ms")
    pending = []
    deadline = None
    for frame in frames:
        now = frame["at_s"]
        kinds = {e["kind"] for e in frame["events"]}
        if pending and (now+1e-9 >= deadline or "gap" in kinds or frame["index"] != pending[-1]["index"]):
            yield pending, min(deadline,now)
            pending = []
        if not pending:
            deadline = now+span_ms/1000
        pending.append(frame)
        if kinds & URGENT or (preserve and frame["update_sequence"]%4==0):
            yield pending, now
            pending = []
    if pending:
        yield pending, pending[-1]["at_s"]


def merge(batch, sequence):
    return dict(batch[-1], events=[event for f in batch for event in f["events"]], update_sequence=sequence)
