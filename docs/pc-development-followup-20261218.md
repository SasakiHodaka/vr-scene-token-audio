# PC Development Follow-up — 2026-12-18

## Current state

- Latest provisional area average: **90.0%**; PC pre-device target: **92.6%**; remaining gap: **2.6 points**. This remains an estimate, not a measured completion ratio.
- Domain estimates: Scene Token 99.5%, communication 98%, learner VR 76.5%, expert support 88.5%, AI/audio/history 87.5%.
- Python suite after production changes: **607/607 passed**. Receiver C# stub harness: **5/5 passed**. Actual Unity managed DLL compile and DTO contract smoke: **2/2 Ollama learner-delivery fixtures passed**.
- Visible master subset: **51 complete / 3 open**. This remains a subset of 221 master items; the separate research CSV has 224 rows.
- Latest closeout and evidence: [docs/pc-development-closeout-20261218-90pct.md](pc-development-closeout-20261218-90pct.md). Work elapsed about 185 minutes by UTC turn timestamps. Unity Editor/Quest/physical checks remain unverified.

## Code changes

1. Voice packet de-duplication now uses a bounded 64-key LRU. An active stream retains its duplicate window while short-lived streams churn.
2. A stalled local recognizer keeps its ASR backlog bounded at eight clips, logs the oldest-clip drops, and drains after the recognizer recovers. This behavior is now regression-tested.
3. HTTP request logging now separates request/response body bytes, header bytes, and total HTTP bytes.
4. Detail requests slice the contiguous sequence window before projecting event data. A 10,000-row boundary/filter regression protects the result.

## Measurements

### Voice and tests

- LRU replay suppression, packet gap, queue overflow, ASR discontinuity, and slow-recognizer behavior covered by focused tests.
- Full suite after source changes: **603/603 passed**. One earlier full-suite attempt hit a transient Windows LAN `ConnectionAbortedError`; its isolated retry and subsequent complete runs passed.

### HTTP framing

- 1,000 synthetic sequential localhost actions in 35.15 seconds: request body 95,000 B; response body 288,926 B; HTTP headers 359,000 B; HTTP total 742,926 B. Headers account for 48.3% of measured HTTP traffic.
- Artifact: `docs/http-overhead-smoke-20261218-1000.json`; 100-request record: `docs/http-overhead-smoke-20261218.json`.
- TCP/IP framing, TLS, LAN, Quest, and actual VR action rates were not measured. Ledger item P11-11 remains partial.

### History retrieval

- The paired benchmark compares full projection and bounded sequence-window projection on identical restored source rows. It keeps both outputs alive during timing and asserts exact response equality and complete coverage.
- At 50,000 synthetic events, full/bounded lookup median times: 10-row window **468.68/0.078 ms**; 100-row window **464.73/0.120 ms**; 1,000-row window **488.21/0.423 ms**. JSON archive restore remained about **138–142 ms**.
- Artifact: `docs/history-cost-smoke-20261218-paired.json`; runner: `Tools/pc_history_cost_smoke.py`.
- These are synthetic development measurements. Disk I/O, network, receiver apply, Unity/Quest and final research evaluation remain outside scope. P04-08 is partial.

### Previous real-model PC loop

The retained Ollama record (`docs/ollama-pc-e2e-smoke-20261218.json`) covers synthetic drone and panel-kit scenarios. qwen3:4b selected `check_socket`; deterministic grounded Scene Token guidance was reviewed/approved, delivered, and linked to later attachment outcomes. This was not physical VR work and not free-form model instruction generation.

## Remaining work

- Continue PC-executable development toward 92.6%; do not stop at a single completed subtask.
- Remaining visible checks include Unity runtime verification and remote-network overhead. The Unity Editor/Quest are unavailable in this run.
- P04-08, P11-11 and P16-08 have new partial PC evidence in the research ledger; P07-03 real Groq evaluation and P10-13 final long-running collaboration evaluation remain unperformed; P16-09 requires Unity/AI runtime measurement.
- Full-task status must be reconciled against its 221-item master register; the separate 224-row CSV remains a separate ledger.

## Updated files

`Tools/pc_voice.py`, `Tools/pc_support_loop.py`, `Tools/tests/test_pc_support_loop.py`, `Tools/pc_http_overhead_smoke.py`, `Tools/pc_history_cost_smoke.py`, `docs/development-master-list-20261217.md`, `docs/progress-20261218-latest.md`, `docs/research-task-ledger-20261208.csv`, and `RESUME.md`.

## Post-change real Ollama integration repeat

After the voice and history-window changes, `Tools/pc_ollama_e2e_smoke.py` was rerun against local `qwen3:4b` for both synthetic scenarios. Drone: model selected `check_socket` in 2,702.34 ms; approved delivery status `guide`; later result `attached_after_approval`. Panel-kit: same selection in 401.94 ms; approved delivery `guide`; result `attached_after_approval`. Artifact: `docs/ollama-pc-e2e-smoke-20261218-followup.json`. This reconfirms the PC software loop only; it is synthetic and does not validate physical VR, Quest, real audio, or causal benefit.

- Canonical 1,000-action HTTP data now includes the synthetic session ID and sequence 6–1006: `docs/http-overhead-smoke-20261218-1000-final.json`. There is no AssemblyDefinition for this pure transport workload (ID/version recorded null).

- Final HTTP 1k distribution record is `docs/http-overhead-smoke-20261218-1000-final2.json`: elapsed 41.62 s; median/p95 route round-trip 45.36/47.50 ms; median 743 B total HTTP per action, with 359 B of headers. Local route processing is included; no network/VR timing inference.

## Support-history resume memory bound

`Tools/pc_support_loop.py` now restores support history one JSONL line at a time and maintains the 100-case cap during the read. A 250-case plus malformed-line regression blocks whole-file reads and verifies the retained range. Existing resume/outcome test passes. Full suite after changes: **604/604**. Visible subset: 42 complete / 2 open. No progress-point increase assigned.

Visible checkbox count was 42 checked / 2 open before the C# static compile checkbox. The current count is 43 checked / 2 open (45 displayed). The separate CSV contains 224 rows and is not the same checklist.

## Final post-change Ollama repeat

After the support-history streaming change, the local real-Ollama smoke was run once more. Both drone and panel-kit selected `check_socket` with `qwen3:4b`, issued approved `guide` delivery, and observed `attached_after_approval`. Final artifact: `docs/ollama-pc-e2e-smoke-20261218-final.json`. Synthetic PC workbench, not physical VR.

## Static C# receiver compile evidence

`Tools/pc_receiver_static_compile.ps1` compiled `PcReceiverView.cs` and `PcReceiverViewTests.cs` using Roslyn/.NET 8 and minimal Unity/NUnit API stubs. This confirms syntax/type compatibility with that stub surface only; Unity Editor, EditMode, serialization runtime and Quest remain unverified. The displayed partial checklist now counts **43 complete / 2 open** (the Unity runtime and remote network checks remain open).

## Atomic Session replacement follow-up

- `PcReceiverView.Apply` validates the full part list before retiring/clearing an active Session. A malformed new Session can no longer wipe a valid view.
- New test covers malformed zero-quaternion replacement, continued acceptance of the old Session's next sequence, and subsequent valid Session replacement.
- Roslyn/.NET 8 runner result: **5 passed / 0 ignored / 0 failed** under mock Unity/NUnit APIs. Unity Editor tests were not run.
- Unity MCP reported **0 connected Editor instances**. Direct batch Editor launch was rejected by automatic command review and was not retried through another route.
- Visible master subset: **44 checked / 2 open**. Provisional areas **99.5/98/73.5/85.5/85**, average **88.3%**; 90% remains open. Work elapsed about **134 minutes** by turn timestamps.
- Python production suite remains at the last completed **604/604**; the latest C# change was checked by the stub harness and did not modify Python source.
