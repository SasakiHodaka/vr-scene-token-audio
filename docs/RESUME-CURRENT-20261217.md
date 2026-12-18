# Current resume checkpoint — 2026-12-17

This checkpoint supersedes earlier notes in this repository that describe prerequisite removal as a physical cascade. Keep existing uncommitted changes; do not reset, clean, or overwrite them.

## Current state

- Provisional overall development estimate: **83.8%**. Area estimates: Scene Token 98%, communication/realtime 95%, learner VR 66%, expert support 81%, AI/audio/learning 79%. These remain estimates, not task-completion ratios.
- Last full Python run: `python -B -m unittest discover -s Tools/tests` → **580/580 passed, 58.197 s**.
- `git diff --check` and `py_compile` for the changed Python modules passed.
- Unity Editor and Quest were unavailable. C# compilation, EditMode/PlayMode, and device behavior are **not verified**. No `.csproj` or Unity assemblies are present in the workspace.

## Latest completed work

1. **Physical state versus logical DAG state:** detaching a prerequisite writes one detach observation for that part only. Downstream attachments remain in the physical observation map; their phases become derived `invalidated` entries until prerequisites are restored. Reattaching the prerequisite revalidates still-present attachments without synthetic attach events.
2. **Integrated Scene Token:** `pc-support/1.assembly_progress` maps to `scene-token-integrated/1.layers.base.processes.value.derived_assembly_progress`. Observed process states stay in a separate tagged field. The assembly definition reference is exposed in the catalog/extension.
3. **Receiver and Unity payload:** expert display can recover workflow progress from the integrated token without consulting the source archive. Unity JSON includes observed processes, definition ID/version, and progress DTO fields.
4. **Concurrent failures:** recent observed rejection events are retained and the event that triggered the current support check is marked `current_trigger` for expert review. This does not produce automatic multi-part instructions.
5. **Session switch:** `PcReceiverView` now resets on an active Session ID change, accepts the new Session sequence, and rejects recently retired Session IDs. A Unity EditMode regression was added but not run.

## Actual PC observation example

After detaching only `base-rail` in the panel-kit fixture:

```json
{
  "detach_events": [{"part": "base-rail", "target": "rail-slot"}],
  "still_observed_attached": {
    "left-panel": "left-slot",
    "right-panel": "right-slot",
    "cross-brace": "brace-slot"
  },
  "completed_phases": [],
  "invalidated_phases": [
    "install-left-panel",
    "install-right-panel",
    "install-cross-brace"
  ],
  "ready_phases": ["install-base-rail"]
}
```

Each invalidated entry carries `physical_attachment_preserved: true`. This is development-fixture output, not a physical Unity observation.

## Files to resume from

- Implementation contract: `docs/scene-token-assembly-state-semantics-20261217.md`
- DAG integration and regression notes: `docs/assembly-dag-workflow-integration-20261217.md`
- Workflow definition: `docs/fixtures/assembly-panel-kit-dev-v1.json`
- Main implementation: `Tools/pc_guidance.py`, `Tools/pc_rework_trial.py`, `Tools/pc_support_loop.py`, `Tools/scene_token_integrated.py`, `Tools/scene_token_interpreter.py`, `Tools/pc_receiver.py`
- Unity static integration: `Assets/Scripts/SceneTokenAudio/Runtime/PcReceiverView.cs`, `Assets/Scripts/SceneTokenAudio/Capture/SceneTokenHttpBridge.cs`
- Regressions: `Tools/tests/test_pc_assembly_workflow.py`, `Tools/tests/test_pc_guidance.py`, `Tools/tests/test_pc_support_loop.py`; Unity-only case in `Assets/Tests/EditMode/PcReceiverViewTests.cs`

## Next work, in order

1. Reconcile old master-list wording that still claims a physical cascade; use the semantics in this checkpoint as authoritative.
2. Finish task 2 PC edge cases: simultaneous support-candidate conflict handling, interruption/resume against the generic DAG, and definition mismatch at each consumer.
3. Finish task 3 field contract against actual code and receiver behavior; maintain observed / derived / predicted distinctions.
4. Continue tasks 4–6 with static Unity contract checks and PC integration where possible. Mark all Editor/Quest/runtime checks pending; do not claim C# compiled.
5. Then proceed through tasks 7–12. Keep final research evaluation deferred.
6. After Python changes, run `python -B -m unittest discover -s Tools/tests`, `git diff --check`, and targeted `py_compile`. Unity tests require the user’s Editor environment.

Do not update the percentage merely for adding code. Keep **83.8%** until integrated work and verification justify a change.

## 2026-12-18 Codex execution addendum

- Local Ollama `qwen3:4b` was run in two versioned PC workbench Sessions: drone (`drone@dev-1`) and `panel-kit@dev-1`.
- Both runs exercised observation → integrated Scene Token → real local model → grounded expert candidate → approval → learner attachment → persisted outcome. Ollama selected `check_socket` in both; candidate origin was `local-ai`. The panel-kit instruction identified `left-panel`/`right-slot` as rejected and `left-slot` as the declared target. The drone instruction identified `magnetic-leg`/`board-slot` as rejected and `leg-socket` as the declared target.
- Both archives recorded `target_attached_after_support`; `causal_effect` remains `not_established`. This is a PC development smoke check, not human efficacy evidence. Durable event logs: `C:\TEMP\scene-token-real-ollama-9ake6epg\drone\events.jsonl` and `C:\TEMP\scene-token-real-ollama-veksrniq\panel-kit\events.jsonl`.
- Full Python suite passed **580/580** in 58.582 s; `git diff --check` passed. An earlier full run had one timing-boundary timeout in `test_ambiguous_failure_question_produces_grounded_reviewable_rule_candidate` and a worker-stop timeout during cleanup. The test passed alone and the full rerun passed; record as a transient timing failure, not as a resolved code defect.
- Remaining environment boundary: Unity Editor/assemblies and Quest were unavailable. C# compilation, EditMode/PlayMode, browser end-to-end UI, physical microphone/ASR, and device/network behavior remain unverified. Do not claim runtime completion or raise the overall estimate from this smoke check.
- Resume priority: close any uncovered Task 2/3 edge contracts, then continue learner/expert/AI PC work and tasks 7–12. The Task 2/3 checks reviewed here already include concurrent rejection retention/current-trigger ordering, archive-based DAG resume, identity-mismatch hold, and stale candidate invalidation in current code/tests. The old checklist entries must be reconciled against the 2026-12-17 checkpoint before marking complete.

## 2026-12-18: learner rotation guidance and definition-derived forecast

- Fixed the rotation evidence contract: the producer/receiver field is `rotation` (quaternion), and a numeric guide requires a fresh, finite, normalized observation for both part and target. Rotation is included in C5/C6 purpose projections. A variable-shadowing defect that dropped task/part context from support decisions was corrected.
- Learner Unity support now receives part/target quaternions, validates them with the positions and evidence, renders a shortest-arc rotation cue, and includes the angle with dialogue text. Replacing a guide with hold/completion clears the cue; prior support ID, stale ordering, and session reset handling remain in place. PlayMode coverage was extended; it is static-only here.
- Forecast candidate semantics now explicitly identify definition-derived eligibility (not an observed fact or behavioral prediction), list required parts and readiness (`unknown` is not mislabeled missing), preserve evidence, sequence validity, uncertainty, expiry, and invalidation causes.
- Actual synthetic PC guide decision example: `status=guide`, task `board-mount`, part `board`, target `slot-A`, positions `(0,1,0) -> (1,1,0)`, identity quaternions for both, reason `qualified-attachment-guidance`, evidence `unit/1` through `unit/7`. This is a Python fixture, not Unity acquisition.
- Verification: `python -B -m unittest discover -s Tools/tests` **581/581 passed** (57.301 s); targeted `py_compile` and `git diff --check` passed. Unity Editor, Unity assemblies, and a Unity project file are unavailable; Unity compile/PlayMode/Quest and device runtime remain unverified. A separate .NET stub compile was added below.
- Progress estimate based on verified PC/static additions: Scene Token **98%**, communication **95%**, learner **68%** (was 66), expert **82%** (was 81), AI/audio/learning **80%** (was 79), mean **84.6%** (was 83.8). This does not count Unity runtime completion. The 90% target remains open.
- Master-list visible checkboxes before this addendum: **13 done / 7 open** (20 visible items; the separate 221-item total includes work not represented as checkboxes here). Do not infer overall completion from that subset.
- Next: expert browser interaction and support-candidate conflict/staleness through PC integration; then domain-aware multi-step forecast/history, voice/network/stability/diagnostics. Device-only checks stay explicitly pending.

- Follow-up regression: zero quaternion is rejected by observation decoding; a rotation older than 1.5 s produces `hold/rotation-stale` even when both position samples are fresh. Targeted work-support tests: 8/8 passed. Full suite initially hit one Windows LAN test `ConnectionAbortedError` (10053); `test_pc_support_loop.py` passed 63/63 alone and the subsequent full suite passed 581/581 (57.301 s).
- Definition-derived forecast sample (synthetic): eligible `install-panel`; required part `panel`, readiness `unknown`, `missing_part_ids=[]`, evidence `forecast-demo/1..4`, `is_observed_fact=false`, invalidated by process change/workflow change/observation gap.

- Expert browser view: added a coexisting-observations list that labels `current_trigger` versus `coexisting`, shows part/target/status and source event ID, and clears/hides when none remain. Playwright loaded the actual PC application from its local session server (`--no-ai --synthetic-head`), injected two synthetic issue records, rendered (`left-panel -> right-slot`, current trigger `session/12`; `brace -> brace-slot`, coexisting `session/9`), then confirmed the panel hides and rows clear on an empty update. This verifies browser rendering and clearing, not a live multi-failure support decision.
- Revised provisional areas: Scene Token 98%, communication 95%, learner 68%, expert 83%, AI/audio/learning 80%; mean 84.8%. Visible master-list checkboxes remain 13 complete / 7 open; 90% target not reached.

### 2026-12-18 visible checklist delta

- [x] Reject malformed and stale rotation evidence before producing numeric guidance (PC regression coverage).
- [x] Render multiple observed support failures with current-trigger priority and evidence IDs in the expert browser view (Playwright smoke).
- Visible checklist count after this session: 16 complete / 7 open (23 listed checkboxes). This is a partial view of the larger 221-item master list.

- C# compile smoke: `SceneTokenWorkSupportView.cs` compiled with the installed .NET 8 SDK against temporary Unity API stubs: 0 errors, 13 nullable-reference warnings from the standalone harness. This checks C# syntax and referenced member shapes only; it is not compilation against Unity assemblies. Unity Editor/Quest runtime remains pending.
- [x] Compile the learner support view with the available PC C# compiler and a minimal API-stub harness.

- Current estimate after the stub compile: Scene Token 98%, communication 95%, learner 69%, expert 83%, AI/audio/learning 80%; provisional mean 85.0%. This remains below the 90% requested target.

- 1,000-update synthetic localhost benchmark: 1,002 token exchanges plus 1,001 expert state polls; incremental capture exactly matched full-history replay. Mean/p95 send-to-receiver 21.455/30.095 ms; receiver full-route mean/p95 6.425/6.338 ms; integrated transport 3,423,309 B; expert state polls 9,161,266 B; combined HTTP body 12,584,575 B. Final source-state SHA-256 `60cbaa9a9a9989d1cf72c9586fbf1762e0bff6511c388fe8b9c4e1cc578c4089`. Machine generated; localhost/synthetic only, no fault injection or Quest. Artifact: [benchmark JSON](integrated-http-1000-update-20261218.json).
- Benchmark correction: the full-replay assertion now excludes sender-side `changes` and separately derived `assembly_progress`; those are not part of the captured source projection. The previous comparison reported a false mismatch with an empty differing-key list.
- [x] Measure 1,000-update integrated localhost transport, receiver timing, HTTP bytes, and full-replay equivalence; retain JSON output.
- Current provisional areas: Scene Token 98%, communication 96%, learner 69%, expert 83%, AI/audio/learning 80%; mean 85.2%. Visible master checklist: 17 complete / 7 open (24 listed items). The 90% target remains open.

- Corrected browser-profile 10,000-update benchmark: 10,002 integrated exchanges and 10,001 expert polls; replay equivalence true. Mean/p95 send-to-receiver 21.142/30.196 ms; receiver-route mean/p95 6.427/6.495 ms; full-history replay 723.351 ms. Combined HTTP body 69,404,064 B versus 126,900,362 B in full-detail mode (-45.3%); expert state polls 34,205,115 B versus 91,701,413 B (-62.7%). 39 checkpoints. Artifact: [expert-display 10k JSON](integrated-http-expert-display-10000-20261218.json). Synthetic localhost only; not a soak or network-fault test.
- Scheduled-rate smoke: 8 updates each at 1/5/10/20 Hz, 32 total; zero missed next-update deadlines. At 20 Hz, mean interval 50.028 ms, max schedule lag 35.818 ms, p95 send 35.189 ms. Artifact: [frequency JSON](integrated-update-frequency-20261218.json). The short window does not establish sustained real-time performance.
- Benchmark now mirrors the expert browser with `display_only=true` and forecast-ID reuse. 1k and 10k outputs confirm transport-state deltas reconstruct the same captured source as full-history replay.
- [x] Verify 10,000-update expert-browser-profile delivery and full-replay equivalence.
- [x] Measure scheduled localhost input at 1/5/10/20 Hz with no missed deadlines in the short smoke.
- Current provisional areas: Scene Token 98%, communication 97%, learner 69%, expert 83%, AI/audio/learning 80%; mean 85.4%. Visible master checklist: 19 complete / 7 open (26 listed items). The 90% target remains open.

- Expert poll pacing: bounded the client refresh to a 33 ms target interval (maximum 30 Hz) while subtracting request duration; a failed expert-view delta now waits for the next serial tick to request a snapshot instead of launching an overlapping immediate poll. The actual PC application loaded in Playwright; the configured interval was 33 ms, stale delta base was rejected, page console had 0 errors. In this Playwright context only 1 state poll arrived in a 2 s wait, so effective 30 Hz was not measured (likely timer throttling); verify in a foreground browser before claiming the achieved rate.
- [x] Bound expert browser refresh and remove immediate duplicate poll on stale-delta resync; validate the app page and delta rejection in Playwright.
- Current estimate: Scene Token 98%, communication 98%, learner 69%, expert 83%, AI/audio/learning 80%; provisional mean 85.6%. Visible checklist 20 complete / 7 open (27 listed). Overall 90% remains incomplete.

### 2026-12-18 audio packet-loss follow-up

- Audio transport remains mono PCM16 at 16 kHz for backward compatibility. FFmpeg on this PC exposes `libopus`, but no Opus wire-format negotiation, browser decode path, latency budget, or mixed-client compatibility test exists; compression is therefore not enabled yet.
- Fixed a data-integrity issue: when a sequenced stream reports missing packets, discard that speaker's partial ASR/VAD capture before accepting the next frame. Previously the PCM chunks could be concatenated across the gap, potentially creating a false continuous utterance. The delivery path still reports `gap_before`; a retry of the same sequence remains deduplicated.
- Regression: the voice packet test now makes sequences 1 and 3 with a missing sequence 2, confirms the delivery gap metadata, and verifies the ASR buffer contains only the post-gap packet. Targeted test and Python byte compilation passed.
- [x] Prevent ASR/VAD audio from joining across a detected packet sequence gap.
- Current five-area estimate: Scene Token 98%, communication 98%, learner 69%, expert 83%, AI/audio/learning 81%; mean **85.8%** (equal-weight provisional mean; target 90% not reached). Visible master checklist: 21 complete / 7 open (28 visible checks, partial subset of the 221-item register).
- Next PC-only work: inspect audio queue overflow observability, then bounded session/stream cleanup and diagnostics. Opus evaluation, end-to-end voice playback, sustained browser polling, real network fault/reconnect and Unity/Quest runtime remain open.

### 2026-12-18 voice continuity and bounded-queue handling

- On receiving a sequenced voice packet gap, the current speaker's partial ASR/VAD PCM is discarded before the next packet is accumulated. A consecutive sequence with a discontinuous microphone sample clock (sample index jump or clock ID change) also resets the partial capture. A changed stream ID resets it as well, which prevents utterances from crossing reconnects/page reloads.
- The bounded 24-packet receive queue now logs an explicit `voice_queue_overflow` record (recipient, dropped stream/sequence, capacity) and annotates the first retained packet with cumulative `gap_before`. Browser playback translates that count into a bounded silence interval (200 ms per missing frame, capped at 1 s), preserving a perceptible break instead of joining audio continuously.
- Test evidence: after the earlier run, full Python suite **584/584 passed** in 58.232 s. It includes packet-loss ASR reset, sample-clock discontinuity reset, stream-ID reset, receive-queue overflow metadata, and duplicate suppression. `node --check Tools/pc_audio.js`, Python `py_compile`, and `git diff --check` passed.
- [x] Discard partial ASR/VAD PCM across transport sequence gaps, sample-clock discontinuities, and stream changes.
- [x] Log bounded receive-queue drops and surface loss to the client as a timed playback gap.
- Current five-area estimate: Scene Token 98%, communication 98%, learner 70%, expert 83%, AI/audio/learning 82%; equal-weight provisional mean **86.2%**. Visible checklist: 25 complete / 7 open (32 displayed checks; the full 221-item register has additional non-checkbox entries). The 90% target remains incomplete.
- PCM16/16 kHz wire compatibility is retained. `libopus` availability was observed in local FFmpeg, but no negotiated codec, browser decoder, streaming encoder integration or latency/quality comparison has been built. Audio end-to-end and Quest microphone verification remain open.

### 2026-12-18 multi-issue support ordering

- Multiple observed rejected attachments are now explicitly sorted by: current triggering observation first, then observed evidence recency. The assessment carries `priority_rank`, `priority_reason`, `age_s` (rounded to 0.001 s), and `freshness` (`fresh` through 10 s, `aging` afterward). It also records `support_priority_basis`; if a task/part link cannot establish work impact, the value is `unknown_without_task_link` rather than an invented risk score.
- Synthetic panel-kit assessment: `event/10` (`left-panel -> right-slot`) rank 1/current trigger/0.0 s/fresh; `event/9` (`right-panel -> brace-slot`) rank 2/coexisting/0.1 s/fresh. The result holds `position_or_orientation` missing and does not claim a causal effect. This is fixture output, not physical experiment data.
- Verification after this change: targeted assessment and simultaneous-failure tests passed; full Python suite **584/584 passed** in 57.599 s. Browser JS syntax, changed Python byte compilation, and `git diff --check` passed.
- [x] Make support-candidate ordering deterministic and return its observed-evidence/recency rationale without promoting unknown work impact to fact.
- Current estimate: Scene Token 98%, communication 98%, beginner 71%, expert 84%, AI/audio/learning 83%; simple equal-weight mean **86.8%**. Visible checks: **26 complete / 7 open (33 shown)**. This remains a provisional implementation estimate, below the 90% target.
- Current working visualization/report: [2026-12-18 progress view](progress-20261218.md). Full 221-item ledger remains partially represented by the visible checkbox subset.

### 2026-12-18 receiver journal replay CLI

- `Tools/pc_recovery.py JOURNAL.jsonl` now validates and replays the persistent receiver journal in an independent strict receiver. Its `pc-delivery-replay/1` report includes integrity status, SHA-256 of source bytes, delivery/replay counts, restored checkpoint, and a provenance field that does not guess whether source data was measured or synthetic. `--include-state` returns complete reconstructed receiver state; `--output FILE` saves the report.
- Subprocess regression writes two snapshots, invokes the real CLI, and verifies digest shape, 2/2 replay, checkpoint sequence 2, and final board position `[9,0,0]`.
- Full Python suite after this tool: **585/585 passed** in 57.474 s. Visible checks: **27 complete / 7 open (34 shown)**. The separate 221-item master ledger is still only partially represented.
- Progress remains a provisional **86.8%**. Next: convert captured session logs into reusable named regression scenarios, then continue PC-only rate/fault/long-run measurements; Unity and device work stays explicitly unverified.

### 2026-12-18 foreground browser measurement and final verification

- Browser diagnostics send one render ACK per five changed updates and persist `sample_every_updates`. A route regression verifies the sampling metadata. This reduces diagnostic posts, but the short active-rate measurement showed no material throughput improvement.
- Local PC app in a foreground Playwright tab (`--no-ai --synthetic-head`): 20 synthetic wait updates, 50 ms requested spacing, 2,089.1 ms total; 20 UI polls, mean 105.326 ms interval (p95 111.5; max 139.7), 9.574 updates/s. Four sampled draw ACKs averaged 13.35 ms. The configured 33 ms/nominal 30 Hz target was not met. This is local synthetic UI evidence, not Unity/Quest or remote networking. See [poll data](foreground-browser-poll-20261218.json).
- Final full Python suite after all changes: **586/586 passed** in 58.342 s. JavaScript syntax, changed Python `py_compile`, and `git diff --check` passed.
- The 10-second failure freshness boundary is explicitly `provisional_rule_not_empirically_tuned` in assessment output. Visible checklist: **28 complete / 7 open (35 shown)**, still partial relative to 221 items.
- Latest estimate remains 86.8% (Scene Token 98, communication 98, beginner 71, expert 84, AI/audio/learning 83). Continuous work was approximately 38 minutes from available command timestamps; no precise stopwatch start was recorded. Target 90% is still open.
- Next PC-only work: diagnose the active browser update bottleneck and convert captured sessions into named replay/regression fixtures. Then continue audio codec, network fault/reconnect and long-run monitoring. Unity/Quest remains unverified.

### 2026-12-18 deterministic captured-session fixture

- Saved the foreground browser session's 90-event observation archive as `docs/fixtures/foreground-browser-poll-20261218-observations.jsonl`; sidecar metadata includes exact SHA-256, synthetic persona-simulation provenance, event counts, simulated-time range, and explicit absence of physical event timing/human Unity operation.
- Added regression to read and validate the fixture, regenerate its 984-token packet deterministically, and restore an independent W delivery. This makes one captured PC session reproducible; generic arbitrary-session-to-test conversion remains open.
- Full Python suite after this addition: **587/587 passed** in 61.552 s. Targeted fixture regression passed; Python byte compilation, JavaScript syntax check and `git diff --check` passed.
- Visible checklist is **29 complete / 7 open (36 shown)**. The overall estimate remains provisional at **86.8%** (98/98/71/84/83); the 90% target is not met.
- Continuous development measured by available timestamps is approximately **47 minutes**; start-time stopwatch is unavailable.
- Next: keep addressing PC-only polling and transport gaps, make fixture export reusable for arbitrary sessions, then continue audio/stability tasks. Unity Editor and Quest checks remain pending.

### 2026-12-18 reusable observation-fixture exporter

- Added `Tools/export_observation_fixture.py`: validates an observation JSONL with the existing pipeline contract, preserves the original bytes, records checksum, execution mode, source labels, event counts, sequence/time span and capture identity, and refuses to overwrite source/output/metadata. The exporter explicitly does not assert physical event timing or verified human operation.
- A subprocess regression exports the saved synthetic session, confirms exact source bytes and provenance in the sidecar, and verifies a repeated export exits 2 without modifying the existing fixture. Deterministic token replay remains checked from the fixture.
- Final full test suite: **588/588 passed** in 59.478 s. Targeted exporter/replay tests, JS/Python static checks, and `git diff --check` passed.
- Visible master checks: **30 complete / 7 open (37 shown)**. Current provisional progress **86.8%** (98/98/71/84/83); still short of target 90%. Continuous work was approximately 50 minutes based on available timestamps.
- Fixture export for schema-valid observation logs is complete. Remaining gaps include browser update-rate improvement, negotiated Opus, network/reconnect faults, long-session resource monitoring and all Unity/Quest execution.

### 2026-12-18 sequential action acknowledgement and sustained trace

- The short browser trace showed that sequential workbench actions performed a POST followed by a `/state` GET solely to discover the just-accepted version. The accepted move ACK now includes the current Scene Token `version`, so the next sequential action can use it without that extra request. A route regression verifies that the returned version matches the accepted token and sequence.
- Foreground Playwright exercised 100 synthetic actions at 50 ms requested spacing. The event journal recorded 100 consecutive action captures; inter-capture median was 50 ms and p95 55 ms. One 44,698 ms outlier occurred while the browser evaluation was interrupted/truncated, so elapsed average is not used. The last 100 corresponding delta POSTs had HTTP response-time mean 20.2 ms (the logged metric is mean, not median). This is localhost Python workbench simulation, not Unity, Quest, LAN, or human operation. Raw trace: `SceneTokenLogs/pc-loop-20261218-174251-066524/events.jsonl`.
- Final full suite after the ACK change: **589/589 passed** in 61.881 s. Unity/Quest execution remains unverified.
- Visible master subset: **31 complete / 7 open (38 displayed checks)**. Estimate remains conservatively **86.8%** (98/98/71/84/83): a protocol round-trip reduction does not by itself close enough end-user capability to justify a percentage increase. 90% remains open.
- Total continuous work is approximately **55 minutes** by command timestamps; no stopwatch marker exists. Continue with PC-only fault/reconnect, browser expert workflows, audio transport, and sustained resource measurements; hardware-only checks remain pending.

### 2026-12-18 browser Opus feasibility probe

- WebCodecs Opus encode/decode was exercised in local HeadlessChrome using a synthetic 440 Hz mono tone, 16 kHz, 200 ms, and 16 kbit/s. 6,400 PCM16 payload bytes became 467 Opus bytes in 11 chunks (13.70x payload-only reduction); decoder round-trip succeeded using a 19-byte decoder description.
- Decoder output was 48 kHz and 217.833 ms for the 200 ms input, exposing resampling and codec-delay details the packet contract must handle. No speech-quality, network-loss, Quest, or Unity decoder test was performed. PCM16 remains the active transport format.
- Full measurement: [browser Opus probe](browser-opus-feasibility-20261218.json). Browser codec feasibility is complete; negotiated protocol and Unity decoding remain open. Audio/learning estimate moves from 83% to 84% on this bounded evidence; overall provisional estimate **87.0%** (98/98/71/84/84).
- Next executable work: exercise burst loss/reconnect and sustained memory/queue behavior; keep codec negotiation open pending endpoint compatibility.

### 2026-12-18 bounded runtime observation-frame retention

- A 300-action synthetic long session (each `wait` advances 12 simulated seconds; 3,600 simulated seconds total) showed the live incremental packet retained 3,601 per-second frames. Python `tracemalloc` current/peak reached 19.92/20.38 MB while the durable JSONL archive was 115,815 bytes.
- `IncrementalObservationPacket` now supports an optional positive frame-history limit. PC runtime sessions retain the newest 256 frames; the full append-only observation archive and incremental F2 history remain in place. Offline/reference callers retain unlimited history by default.
- Same scenario after the change retained 256 frames, with 1.86 MB current / 2.86 MB peak traced heap and the same 115,815-byte archive, at 10.458 s measured processing time (before: 10.245 s). This is one synthetic run each and Python heap only, not RSS or device/network performance.
- Added regression for latest-token parity, frame-range trimming, same-frame event retention, and invalid limits. Targeted retention/retry/restart regressions pass. Final full Python suite: **592/592 passed** in 60.009 s. Python compilation, JavaScript syntax, JSON parsing, and `git diff --check` passed.
- Raw measurements: [sustainability smoke JSON](session-sustainability-smoke-20261218.json). User-facing historical detail remains in the archive; live packet-frame inspection is now bounded to 256 seconds.
- Unity readiness was checked: Unity MCP reports **0 connected Editor instances**. `.NET` is installed, but without Unity assemblies this does not enable a meaningful Unity project compile; C# compile/runtime verification remains unclaimed.

### 2026-12-18 browser learner correction visualization

- The learner canvas now draws a dashed target-pose ghost, a movement arrow, target-mount ring, and correction label only when the approved support ID's Scene Token version matches the current state and its coordinate frame matches. It supports both exact socket-pose correction and the existing simulated-workbench delta/yaw contract. A newer Scene Token clears the old overlay; support state changes trigger a redraw even when the pose token is unchanged.
- Playwright integration on local synthetic `simulated_workbench` produced approved guidance for `magnetic-leg` → `leg-socket`: +2.5 cm X and -90° yaw. Actual canvas label: `承認済み案内: magnetic-leg  移動 2.5cm / 0.0cm / 0.0cm  回転 -90.0°`. After a new `wait` Scene Token, the old hint was absent and no guidance label rendered.
- Saved screen: [learner guidance view](learner-guidance-browser-20261218.png); structured capture: [browser verification data](learner-guidance-browser-20261218.json). This verifies the PC browser only, not Unity/Quest.
- Beginner-side PC visualization estimate: **71% → 73%**; revised area estimates 98/98/73/84/84 = **87.4%** equal-weight mean. Visible subset: **35 complete / 7 open (42 shown)**. The 90% target remains open.
- Continuous work elapsed approximately **82 minutes** by the available session timestamps; no stopwatch was started. Current restart point is this addendum. Next PC tasks: broader browser expert/learner scenarios, loss/reconnect, long-run archive/recovery, and support-conflict edge cases.

### 2026-12-18 follow-up: common Scene Token with recipient-specific selection

- Purpose composer defaults now vary by recipient without creating per-recipient token schemas: learner position requests default to XYZ/state proof, expert to XYZ/root proof, and observer to side/reference proof. The actual shared fragment and the selection rationale are retained. Explicit precision/proof overrides the default. A synthetic evidence JSON is saved at `docs/purpose-selection-example-20261218.json`.
- Profiles cover novice and experienced learners, expert, AI, and observer. AI defaults to XYZ/root evidence; experienced learners use the more detailed proof level. Output format remains the common versioned fragment contract.
- Versioned AssemblyDefinition now optionally declares tool IDs and per-phase requirements. Required tools are executable only when a `tool_states` observation is linked by event ID to the current token, has an observation timestamp at or before token time, and has not expired. Explicitly unavailable tools are listed separately from unknown/stale tools. No tool requirements were invented for panel-kit or drone fixtures.
- Tool readiness survives the integrated four-layer projection, expert DTO, and Unity receiver JSON DTO. Added a Unity EditMode regression; no Unity Editor was connected, so it remains static/unrun.
- Multi-failure prioritization now uses matching AssemblyDefinition/DAG state: unmet prerequisites, misattachment, active work, ready work, then other phases. Current trigger and recency break ties. When identity/version does not match, impact stays unknown and observed trigger/recency governs. This ranks for expert review; it does not issue an automatic second instruction.
- Focused Python results: receiver 7/7, guidance 13/13, composition 8/8, PC support loop 70/70, assembly workflow 7/7. Full suite including the legacy drone DAG integration regression: **600/600 passed**.
- `preview()` emits conditional future DAG candidates with required parts/tools, evidence, Scene Token version/sequence/time, and invalidation rules. They are neither observed facts nor behavioral predictions; future tool availability remains unassessed until that phase is current. Example: `docs/tool-forecast-example-20261218.json`.
- Actual local Ollama full-loop smoke passed for drone and panel-kit with `qwen3:4b`: both selected `check_socket`; deterministic validated Scene Token guidance (not free-form LLM text) used synchronized position/orientation evidence for +0.025 m X and 90° rotation correction, was approved, delivered as `guide` with positions, linked the later correct attachment, and restored in the independent receiver before/after approval. Provenance-labeled JSON: `docs/ollama-pc-e2e-smoke-20261218.json`; runner: `Tools/pc_ollama_e2e_smoke.py`. Synthetic PC workbench only.
- Current provisional areas: **99.5/98/73/85.5/85 = 88.2%**. Scene Token, expert support, and AI gained bounded increments for recipient selection, 4-layer lifecycle-contract alignment, DAG-aware ranking/abstention, evidence-bound invalidatable future candidates, and the actual two-scenario Ollama loop. PC workflow/integration and multi-failure tests close four visible items; the 4-layer acquisition/update/transport/retention audit closes another: **41 complete / 1 open**.
- Layer contract matrix: `docs/scene-token-layer-contract-20261218.md`. It documents status semantics, each layer's source/update/send/retention/missing-data policy, snapshot/delta/checkpoint and on-demand detail boundaries.
- Known register mismatch: master document states 221 items, while the separate CSV research ledger contains 224 rows. Do not merge these counts or call either complete. Unity/Quest, on-device tool observation, and user-facing Unity display remain unverified.
- Approximately **73 minutes** of active work by session timestamps; the 120-minute target is not reached. Continue PC work on reconnect fault coverage and long-session replay. Actual prioritized synthetic case: `docs/workflow-priority-example-20261218.json`.
