# Scene Token and communication integration, 2026-12-17

## F2 completion slice

`Tools/incremental_f2_history.py` now supports JSON-safe `scene-token-f2-checkpoint/1` snapshots and restoration. Checkpoint data includes the reducer sequence/identity, cumulative per-part counts, bounded per-part operation tails, held parts, recent operation/rejection context, completeness status, and event-chain digest. A restored reducer can continue processing new observations. The default per-part tail is 256; `Session(..., f2_order_tail=N)` and `--f2-order-tail N` make it configurable. Nonpositive values are rejected. This retains up to N records per observed part, so memory still scales with the number of parts.

A 10,000-operation stream test verifies 5,000 grabs and 5,000 releases, a 256-item tail, JSON serialization/restoration, and matching state after the next event. A separate test verifies a configurable tail of 10 survives restore. Existing integrated checkpoints still contain current state, operation counts, and an observation tail; PC receiver checkpoint restoration now asserts these counters and scope are preserved.

This tests reducer restart from its checkpoint and continuation, not a complete `Session` process restart with live Unity transport. The session event archive remains separate; durable orchestration/session resume still needs an end-to-end test.

## Expert display differential state

`Tools/pc_receiver.py` defines `scene-token-expert-view-delta/1`, including recursive object updates and keyed point-list upserts/removals. The `/state` request can include `expert_view_version`:

- first request or unknown/expired base: full expert view;
- current version: no view body (`expert_view_unchanged`);
- known older version: delta from that cached version.

The receiver keeps at most 128 expert views for delta bases. `Tools/pc_support_loop.html` applies a delta and asks for a full snapshot when the base does not match. For this client mode, the duplicated full integrated view is omitted and the source token is reduced to version, sequence, and change references. Legacy `/state` callers that omit `expert_view_version` retain the original full response.

In the 1,000 pose-update localhost benchmark, the expert-view path delivered 1 snapshot and 1,000 deltas. State-poll body traffic was 6,062,731 bytes; combined source update and state-poll body traffic was 9,478,251 bytes. This is synthetic single-PC traffic; it does not include real network latency/loss or Unity/Quest runtime.

## Event-sensitive Unity observation transport

`Assets/Scripts/SceneTokenAudio/Capture/SceneTokenHttpBridge.cs` now queues observation records and sends batches of up to 64. Pose-only updates are batched at a default 50 ms interval. Any non-pose observation (operation, rejection, speech, session/process/relation event) makes the queue eligible for immediate send. Records remain in sequence and are not dropped. Failed batches stay queued for retry.

The Python receiver accepts `unity-scene-observation-batch/1` with 1..128 records and applies them in order. Previously accepted sequence records are idempotent only if their bytes/fields match; conflicts are rejected. This allows a retry after a lost batch response without replaying work or skipping an important event.

Python-side HTTP tests cover ordered batch acceptance, duplicate batch retry, and conflicting duplicate rejection. Node syntax check passes for the modified inline expert browser client. Unity Editor/PlayMode compile/runtime validation was unavailable: the Unity CLI was not installed and no Unity Editor process was running. Quest and second-device verification also remain pending.

## Verification and estimates

- Final full Python suite: `python -B -m unittest discover -s Tools/tests -p "test_*.py"` — 530/530 passed in 47.926 s.
- Latest 1,000 pose-update benchmark matched full replay at every final projection check; its results are saved as `SceneTokenLogs/f2-incremental-20261217/benchmark-1000-diff-state-final.json`.
- Updated provisional estimates: Scene Token 90%, communication/realtime 82%, learner VR 55%, expert support 65%, AI/audio/learning 55%, overall 69.4% (arithmetic mean; not remaining work time).
- Still open: full `Session` restart/resume, other full-history scans in capture/projection, policy validation for per-part retention as part count grows, real Unity/Quest/second-device communication, and production network fault recovery.
