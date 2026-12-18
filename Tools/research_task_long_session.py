"""Compare order-spine storage and transport costs through 100,000 operations."""
from collections import deque
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import time

from scene_token_history_sync import HistoryReceiver, make_checkpoint

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT_EVERY = 256
WINDOW = 256


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def event_at(sequence):
    return {"sequence": sequence, "event_id": f"session-20261216/e{sequence}",
            "part_id": f"part-{sequence % 32:02d}",
            "target_id": f"socket-{(sequence * 7) % 24:02d}",
            "action": "attach" if sequence % 5 == 0 else "move",
            "at_ms": sequence * 850}


def base_envelope_size(schema, session_id, seq, key, items_len):
    return len(compact({"schema": schema, "session_id": session_id,
                        "sequence": seq, key: []})) + items_len


def evaluate_count(count):
    session = "session-20261216"
    events = []
    event_sizes = []
    full_prefix_bytes = 0
    full_cumulative = 0
    delta_cumulative = 0
    delta_sizes = []
    full_sizes = []
    fixed_sizes = []
    checkpoint_sizes = []
    fixed_items = deque()
    fixed_bytes = 0
    latest_state = {}
    counts = {}
    tail = deque(maxlen=WINDOW)
    checkpoint_cumulative = 0

    for seq in range(1, count + 1):
        event = event_at(seq)
        events.append(event)
        encoded_event = compact(event)
        event_sizes.append(len(encoded_event))
        full_prefix_bytes += len(encoded_event)
        full_now = base_envelope_size("scene-token-history/full/1", session, seq,
                                      "events", full_prefix_bytes + max(0, seq - 1))
        full_sizes.append(full_now)
        full_cumulative += full_now

        delta = compact({"schema": "scene-token-history/delta/1", "session_id": session,
                         "event": event})
        delta_sizes.append(len(delta))
        delta_cumulative += len(delta)

        if len(fixed_items) == WINDOW:
            fixed_bytes -= fixed_items.popleft()
        fixed_items.append(len(encoded_event))
        fixed_bytes += len(encoded_event)
        fixed_now = base_envelope_size("scene-token-history/window/1", session, seq,
                                       "events", fixed_bytes + max(0, len(fixed_items) - 1))
        fixed_sizes.append(fixed_now)

        latest_state[event["part_id"]] = event["target_id"]
        counts[event["part_id"]] = counts.get(event["part_id"], 0) + 1
        tail.append(event)
        if seq % CHECKPOINT_EVERY == 0:
            checkpoint = {"schema": "scene-token-checkpoint/2", "session_id": session,
                          "applied_sequence": seq, "current_state": latest_state,
                          "operation_counts": counts, "order_tail": list(tail)}
            cp_bytes = len(compact(checkpoint))
            checkpoint_sizes.append(cp_bytes)
            checkpoint_cumulative += cp_bytes

    full_snapshot = {"schema": "scene-token-history/full/1", "session_id": session,
                     "sequence": count, "events": events}
    fixed_snapshot = {"schema": "scene-token-history/window/1", "session_id": session,
                      "sequence": count, "events": list(events[-WINDOW:])}
    final_checkpoint = {"schema": "scene-token-checkpoint/2", "session_id": session,
                        "applied_sequence": count, "current_state": latest_state,
                        "operation_counts": counts, "order_tail": list(events[-WINDOW:])}
    full_store = len(compact(full_snapshot))
    fixed_store = len(compact(fixed_snapshot))
    checkpoint_store = len(compact(final_checkpoint))
    delta_receiver_store = checkpoint_store
    full_cumulative = sum(full_sizes)
    fixed_cumulative = sum(fixed_sizes)
    checkpoint_cumulative += delta_cumulative
    rows = {
        "full_snapshot_every_operation": {
            "sender_retained_payload_bytes": full_store,
            "receiver_retained_payload_bytes": full_store,
            "per_send_bytes": stats(full_sizes), "cumulative_payload_bytes": full_cumulative,
            "exact_order_available": True},
        "delta_every_operation_with_256_event_receiver_tail": {
            "sender_retained_event_archive_bytes": full_store,
            "receiver_retained_checkpoint_and_tail_bytes": delta_receiver_store,
            "per_send_bytes": stats(delta_sizes), "cumulative_payload_bytes": delta_cumulative,
            "exact_order_available_for_last_256": True,
            "exact_older_order_requires_sender_archive": True},
        "fixed_256_event_window_sent_every_operation": {
            "sender_retained_payload_bytes": fixed_store,
            "receiver_retained_payload_bytes": fixed_store,
            "per_send_bytes": stats(fixed_sizes), "cumulative_payload_bytes": fixed_cumulative,
            "exact_order_available_for_last_256": True,
            "exact_older_order_available": False},
        "checkpoint_every_256_plus_delta": {
            "sender_retained_event_archive_bytes": full_store,
            "receiver_retained_checkpoint_and_tail_bytes": checkpoint_store,
            "checkpoint_interval_operations": CHECKPOINT_EVERY,
            "checkpoint_count": len(checkpoint_sizes),
            "checkpoint_bytes": ({"total": sum(checkpoint_sizes), **stats(checkpoint_sizes)}
                                 if checkpoint_sizes else {"total": 0, "min": 0, "median": 0,
                                                           "p95": 0, "max": 0}),
            "delta_bytes": delta_cumulative,
            "per_send_delta_bytes": stats(delta_sizes),
            "cumulative_payload_bytes": checkpoint_cumulative,
            "latest_state_recoverable_from_checkpoint": True,
            "exact_order_available_for_last_256": True,
            "exact_older_order_requires_sender_archive": True}}
    return {"operations": count, "schemes": rows}


def stats(values):
    ordered = sorted(values)
    return {"min": ordered[0], "median": statistics.median(ordered),
            "p95": ordered[min(len(ordered) - 1, int(0.95 * (len(ordered) - 1)))],
            "max": ordered[-1]}


def fault_checks():
    events = [event_at(i) for i in range(1, 601)]
    receiver = HistoryReceiver("session-20261216", tail_limit=WINDOW)
    normal = sum(receiver.receive_delta({"session_id": receiver.session_id, "event": e}) == "applied"
                 for e in events)
    duplicate = receiver.receive_delta({"session_id": receiver.session_id, "event": events[-1]})
    stale = receiver.receive_delta({"session_id": "old-session", "event": event_at(601)})

    reordered = HistoryReceiver("r", tail_limit=WINDOW)
    first_reorder = reordered.receive_delta({"session_id": "r", "event": {**events[0], "sequence": 2}})
    second_reorder = reordered.receive_delta({"session_id": "r", "event": {**events[1], "sequence": 1}})
    reorder_final_seq = reordered.sequence

    missing = HistoryReceiver("m", tail_limit=WINDOW)
    missing.receive_delta({"session_id": "m", "event": {**events[0], "sequence": 1}})
    missing_status = missing.receive_delta({"session_id": "m", "event": {**events[2], "sequence": 3}})
    cp = make_checkpoint("m", [{**e, "sequence": i} for i, e in enumerate(events[:10], 1)],
                         tail_limit=WINDOW)
    recovery = missing.apply_checkpoint(cp)
    final_gap_query = missing.query_order(1, 10) is not None
    old_query = missing.query_order(1, 1)
    return {"normal_600_deltas_applied": normal, "duplicate_delivery": duplicate,
            "wrong_session": stale,
            "reorder": {"first": first_reorder, "second": second_reorder,
                        "final_sequence": reorder_final_seq},
            "missing_delta": {"later_event": missing_status, "checkpoint_recovery": recovery,
                              "exact_range_after_recovery": final_gap_query,
                              "pre_checkpoint_old_event_query": "available" if old_query else "unavailable"}}


def main():
    started = time.perf_counter()
    results = [evaluate_count(n) for n in (100, 1000, 10000, 100000)]
    report = {"schema": "scene-token-long-session-sync/1", "generated_at": datetime.now(timezone.utc).isoformat(),
              "data_origin": "deterministic synthetic operation stream; 32 parts, 24 targets, 850ms nominal operation interval",
              "measurement_scope": "UTF-8 compact JSON payload byte counts; no HTTP headers, compression, network RTT, Python heap/RSS, or Unity execution",
              "window_operations": WINDOW, "checkpoint_interval_operations": CHECKPOINT_EVERY,
              "results": results, "fault_checks": fault_checks(),
              "benchmark_elapsed_seconds": round(time.perf_counter() - started, 3)}
    output = ROOT / "SceneTokenLogs" / "long-session-sync"
    output.mkdir(parents=True, exist_ok=True)
    target = output / "latest.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(target.relative_to(ROOT)), **report}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
