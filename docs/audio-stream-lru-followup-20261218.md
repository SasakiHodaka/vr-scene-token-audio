# Audio stream retry reliability follow-up — 2026-12-18

## Change

`Tools/pc_voice.py` used a bounded 64-key map for packet de-duplication, but evicted keys in insertion order. A long-lived stream could therefore lose its de-duplication history while remaining active, allowing an old retry to be queued again after many other streams connected.

The map is now an LRU. New packets and duplicate retries refresh the stream key; only the least recently used key is removed at capacity. Memory remains bounded at 64 stream keys.

## Verification

- New regression: one active stream plus 64 short-lived streams; replay of the active stream's sequence 1 remains classified as duplicate.
- Focused voice regressions: 4/4 passed.
- Slow-recognizer regression: hold the ASR worker, enqueue ten clips, verify the queue remains at its limit of eight and logs both dropped-oldest clips, then release and drain.
- Full suite after both voice changes: **602/602 passed**. An earlier full-suite attempt had one transient Windows `ConnectionAbortedError` in the LAN authentication/relay test; isolated retry and subsequent complete runs passed.
- Progress remains 88.2%: this is a bounded reliability correction, not a defensible whole percentage-point increase.
- Visible checklist count: 42 complete / 2 open; this is a partial subset, not the full 221-item register. The single open visible Unity coordinate/runtime check cannot be completed without Unity Editor/runtime.

## Visual checkpoint

`docs/progress-20261218-latest.md` remains the compact progress chart: 88.2% current, 92.6% PC goal (4.4 points remaining). This follow-up is included in the detailed development master list and in this report.

- Slow-ASR backlog regression added: while the recognizer is blocked, the queue stays at its eight-clip bound, logs both oldest-clip drops after ten queued requests, and drains after release. Focused tests passed; full suite now **602/602 passed**. Visible partial checklist: **42 complete / 2 open**. No point increase assigned; progress remains 88.2% pending broader integration evidence.

- P11-11 PC local HTTP framing is now instrumented in `Session.request()`. Synthetic 100-operation record: 9,500 B request body, 28,804 B response body, 35,900 B HTTP headers, 74,204 B total. `Tools/pc_http_overhead_smoke.py` reproduces it. This is partial only: TCP/IP, TLS, LAN and Quest traffic remain unmeasured. Visible subset: 42 complete / 2 open.

- Full Python suite after HTTP instrumentation and both audio reliability regressions: **602/602 passed** (63.795 s). `git diff --check` passed; only pre-existing repository line-ending normalization warnings were emitted.

## 2026-12-18 paired history optimization

`P04-08` is recorded partial in the 224-row research ledger. `Tools/pc_support_loop.py` now bounds detail event projection to the requested contiguous sequence window before applying filters. The paired same-input benchmark asserts exact response equality; at 50k synthetic events lookup projection fell 460.88 ms → 6.21 ms (98.65%), while complete archive JSON decoding remains 138.34 ms. Data: `docs/history-cost-smoke-20261218-paired.json`. No Quest, physical disk, network or receiver-apply claims. Full Python suite after all code changes: 603/603 passed. Visible checks: 42 complete / 2 open.

- 1,000-operation repeat preserved as `docs/http-overhead-smoke-20261218-1000.json`: 35.15 s; 95,000 B request body; 288,926 B response body; 359,000 B headers; 742,926 B total HTTP. Header fraction 48.3%. This is a local sequential synthetic trace only.

- Authoritative benchmark timing correction: `docs/history-cost-smoke-20261218-paired.json` compares same input and keeps both projection outputs alive during timing. 50k-event full/bounded median lookup: 10-row window 468.68/0.078 ms, 100-row 464.73/0.120 ms, 1,000-row 488.21/0.423 ms. Archive JSON decode remains ~138–142 ms. Earlier estimates in this file are superseded.
