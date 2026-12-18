# Incremental F2 history, 2026-12-17

## Implemented

`Tools/incremental_f2_history.py` now folds each appended observation once. It maintains per-part operation and grab/failure counters, current held-part state, recent rejection context, latest operation context, and a SHA-256 event-chain digest. The sender exposes the latest 256 operation targets per part as `per_part_tail/256`; cumulative counters are exposed only while the observed history is complete and contiguous. A gap makes the reducer abstain from global ordering and cumulative counts. `on_demand_detail` remains the path for older archived event bodies.

`Tools/scene_token_integrated.py` carries the operation-order scope and only publishes counters with complete-session coverage. `Tools/scene_token_interpreter.py` accepts total counts only with that coverage and accepts order checks only with a session-wide spine. In the PC support path, complete counters can answer a count question without requesting old detail; missing/incomplete counts still request scoped detail and abstain if the archive cannot prove full coverage.

## Verification

- `Tools/tests/test_incremental_f2_history.py` compares incremental output with full replay after every update in a mixed Trial sequence, checks gap handling, and checks that the target tail stays at 256 while the complete grab counter continues to 300.
- Focused regression run: 11 tests passed (incremental reducer, PC support count/detail behavior, and interpreter projections).
- Integrated localhost HTTP benchmark: 1,000 pose updates matched full replay; final F2 incremental update median 0.025 ms, p95 0.032 ms, max 0.091 ms. Full-history F2 reference at sequence 1007 took 31.008 ms (single measurement). At 10,000 pose updates, full capture median was 35.624 ms and p95 69.271 ms, versus 199.222 ms median in a prior, non-identical synthetic run. These are not a controlled before/after comparison.
- The 10,000-update benchmark mostly exercises pose updates, not 10,000 operation-history events. It does not prove performance on a long operation spine or real network/Unity/Quest runtime.
- Full test suite after updating the count-summary expectations: `python -B -m unittest discover -s Tools/tests -p "test_*.py"` — 524 tests passed in 47.375 s.

## Remaining F2 work

- The producer still walks all observations for other token projections and support outcome checks; only the F2/speech-context reducer is incremental.
- The retained 256-event per-part tail is a provisional limit. Confirm policy for archival retention, checkpoint recovery, missing archive behavior, and long session changes.
- Operation-count digest/coverage is a completeness assertion, not a replacement for event detail. Preserve the event archive and retrieve scoped details when a question needs event content or the counter coverage is incomplete.
- Run a dedicated long operation-event stream parity/throughput check and verify behavior across process restart and checkpoint restore before treating long-term F2 persistence as complete.

## Progress

This completes the first implementation slice of the F2 priority, but does not change the previously accepted overall system estimate of 68%. Category estimates remain Scene Token 85%, communication/realtime 80%, learner VR 55%, expert support 65%, AI/audio/learning 55%; those estimates require broader completion criteria before revision.
