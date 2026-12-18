## 2026-12-17　PC支援とUnity形式の結合確認

[4層の契約・根拠・測定・残課題](pc-guidance-continuity-20261217.md)。誤部品・誤取付先と模擬姿勢差の案内、逐次予測、履歴照合、Unity形式への発話挿入と再開を確認。実Whisper・Ollama、Edge 2画面、HTTP 1,200更新。Python 559/559（55.258秒）。C# 47ファイルは単体コンパイル成功。暫定96/95/65/79/78、均等平均82.6%。長時間のメモリ、Unity PlayMode、実マイク、Quest、実LANは未確認。研究評価は保留。

# System integration status — 2026-12-17

## Scope and result

Work continues on the system, while large comparative research evaluation remains deferred. The main added capability in this pass is restarting a PC support session from its persisted observation archive and F2 checkpoint.

## Session restart and recovery

`Tools/pc_support_loop.py` accepts `--resume-folder <existing-session-folder>`. The session stores `f2-checkpoint.json` using schema `pc-support-session-checkpoint/1`; the checkpoint state is covered by a SHA-256 digest and written with a temporary file plus atomic replacement. Startup validates the checkpoint against the archived observations. If it is invalid or does not match the archive, F2 is replayed from the archive and recovery is reported as `archive_replay_checkpoint_rejected`. Previously approved support is restored only when its source token version still matches. Unapproved candidates are recomputed from current evidence instead of reviving stale inference output.

Validation added in `Tools/tests/test_pc_support_loop.py` covers checkpoint recovery followed by a new operation, archive replay after digest corruption, and restoring an approved support with its pending outcome link.

## Support assessment and history data

The current observed rejection yields this separate assessment (event ID is an example from the local browser smoke):

```json
{
  "schema": "scene-token-support-assessment/1",
  "observed": {
    "kind": "attachment_rejected",
    "part": "magnetic-leg",
    "evidence_ids": ["<observed-event-id>"]
  },
  "inference": {
    "assistance_need": "support_needed",
    "missing_information": ["position_or_orientation"],
    "source": "event_rules",
    "causal_effect": "not_applicable"
  }
}
```

With no triggering evidence the assessment is `not_indicated_by_current_events`; an unresolved learner question is `clarification_needed`. These are rule-based triage labels, separate from the model-generated or expert-approved support text. The displayed rule-based candidate in the smoke was `取付先を一緒に確認しましょう。` with the same rejection event as evidence. After approval and another matching failed attempt, the reusable case showed `decision: approve`, `result: follow_up_observed`, and `causal_effect: not_established`. The previous text was inserted into the editable draft; it was not automatically sent. A matching later attachment is recorded as `target_attached_after_support`, still with `causal_effect: not_established`.

## Scene Token and transport shape

The integrated token continues to carry a current state projection, version/sequence, evidence and task context, F2 operation counts, recent per-part operation order, and history completeness. The reducer checkpoint persists its state, counters, recent-operation tail, sequence and event digest. Detailed operation rows stay in the observation archive and are replayed or queried when needed.

The current `scene-token-integrated/1` JSON has top-level `identity`, `layers`, `transport`, and `extensions`. `identity` contains source schema/version, session/clock/frame identity, sequence and observation time. `layers.base` contains current scene points/process/time/gap/withheld state, attachments and rotation. `layers.history_summary` contains operation order and its scope, complete operation counts when available, latest event and previous event ID. `layers.situation_dependent` contains failures, stalls, speech context, support and relations. `layers.on_demand_detail` contains event/evidence/detail references, initially marked `not_acquired` when not fetched. Each field is tagged with a status such as `observed`, `not_acquired`, `not_applicable`, or `unknown`; missing detail is not fabricated. Transport marks `snapshot`, `delta`, or `checkpoint` and carries source version/update sequence/base references. `scene-token-checkpoint/2` stores session ID, applied sequence, current state, operation counts and a bounded order tail.

Unity capture batches pose-only observations on a configurable interval (default 50 ms, max batch 64); important non-pose events trigger immediate sending. The Python receiver accepts `unity-scene-observation-batch/1`, processes each batch sequentially, and rejects conflicting duplicate records. Expert state polling uses `scene-token-expert-view-delta/1`: a known base version receives changes, an unchanged version receives no repeated view, and missing/expired versions request a full resynchronization.

The local synthetic 1,000-update transport run recorded 1 snapshot plus 1,000 deltas, 6,062,731 bytes of expert-state polling, and 9,478,251 combined update and poll bytes. These are localhost results, not Unity, WAN, Quest, or two-device measurements.

## Unity side already present

`SceneTokenHttpBridge.cs` sends observations and polls for learner support. `PcReceiverView.cs` reconstructs a receiver-side 3D view from `pc-receiver-unity/1|2` snapshots. `SceneTokenWorkSupportView.cs` reads current session-scoped support, displays the instruction and part/target guidance, and records presentation outcomes. `TrainingSupportController.cs` presents locally validated support/audio and emits evaluation callbacks. `SupportAttemptJournal.cs` writes bounded support-outcome records asynchronously and exposes recent matching training history.

The PC approval now carries `scene-token-support-plan/1`: `assistance_need`, target part/location, an instruction step, optional warning/question, missing-information fields and evidence IDs. The bridge forwards `part_label`, `target_label`, phase, and the nested plan. It emits `guide` with 3D positions only when both positions are present in observed token points; otherwise it emits `hold` with text and names. The Unity HTTP bridge now accepts both statuses and preserves the plan during JSON conversion. A Python regression test covers hold without target pose and guide when both observed positions are supplied. C# compilation remains unverified in this environment.

## Verification

- Support assessment now returns `scene-token-support-assessment/1`, separating observed event/part/evidence IDs from an assistance-need inference and any missing information. An elapsed interval is an optional check-in signal, not a finding that the learner is struggling.
- Support decisions now persist a bounded history case in `events.jsonl`. The case includes matching situation keys, prior instruction, decision, outcome event, outcome sequence and `causal_effect: not_established`. Up to 100 cases are restored after restart; at most 3 exact situation matches are returned with a future candidate. The expert UI can copy an earlier instruction into the editable draft.
- PC browser smoke: a simulated learner sent an attachment rejection; the expert page displayed the grounded candidate and separated assessment, approval delivered the instruction to the learner page, and a repeated matching case displayed the previous support and `follow_up_observed`. The prior text copied into the edit field. This was a same-PC browser simulation, not a Unity/VR test.
- Python unit suite at that pass: **537/537 passed** (`python -B -m unittest discover -s Tools/tests -p "test_*.py"`), including assessment separation, support-history reuse, restart persistence and evidence-bounded Unity guide payloads. After ASR backend selection and transcript provenance work, the current full suite is **540/540 passed**.
- A stored 16 kHz mono Japanese voice clip was passed through the existing Windows ASR adapter. It returned no transcript because this machine has no Windows Japanese recognizer (`No recognizer of the required ID found`). Existing mocked ASR tests still verify the audio-to-Speech-Token integration path.
- Git history on available refs has no `Assets/Training/Scene/Drone Training Capture.unity`. The project has unrelated audio-preview scenes but no Fusion assembly recorder/prefabs that could make one an honest replacement. No existing scene was overwritten. Unity 6000.0.58f2 is installed and pinned by ProjectVersion. No Unity process/MCP Editor was detectable; because sandbox visibility may be incomplete, new scene creation is paused until the user confirms the Editor is closed. If unavailable, create a separate `SceneTokenIntegrationSmoke` scene with the current receiver/bridge components; this would validate transport/support integration, not recreate the missing training scene.
- Unity Editor/PlayMode compile, Quest hardware and a second physical device remain unverified.
- `Tools/run_scene_token_session.py::asr_command` now supports `SCENE_TOKEN_ASR_BACKEND=windows` (default) or `whisper.cpp`, configured with `SCENE_TOKEN_WHISPER_CPP` and `SCENE_TOKEN_WHISPER_MODEL`. `Tools/Invoke-SceneTokenWhisperCppAsr.ps1` adapts stdin WAV to the local CLI and cleans up temporary audio. Transcript events preserve actor, utterance boundaries, audio digest/duration, null confidence, and backend source (`windows_local_asr` or `whisper_cpp_local_asr`). Unit tests cover backend choice, missing configuration and provenance. No Whisper binary/model is installed yet, so the stored Japanese WAV still has no actual transcript. Installing a local runtime/model awaits user approval; no paid/cloud API is used.

## Current provisional progress

| Development area | Progress | Evidence and remaining check |
|---|---:|---|
| Scene Token structure | 95% | Incremental F2, bounded recent tails, checkpoint restore; settle retention policy in live use |
| Communication and real-time behavior | 90% | Delta views, resync, Session restart and batch/immediate event sending; Unity and WAN reconnect behavior unverified |
| Learner VR environment | 60% | Capture bridge and support presentation code exist; Editor/Quest run unverified |
| Expert support environment | 70% | Browser support and Unity 3D receiver code exist; live two-terminal 3D interaction unverified |
| AI, audio and learning | 60% | Situation assessment and support-history reuse now persist and appear with candidates; live microphone/ASR and bidirectional voice remain |

Arithmetic mean: **75% system development progress** (74.6% unrounded), provisional and not a measure of remaining time. This estimate excludes final research evaluation.

## Next implementation and manual verification

Continue with the basic system flow instead of further micro-optimizing transport. After confirming Unity Editor is closed and the user approves generation, create the separate integration-smoke scene in the pinned `6000.0.58f2` Editor; use `SceneTokenHttpBridge`, `PcReceiverView`, and a camera/light, and only attach the capture adapter if the actual Fusion assembly recorder and interaction source are available. Start `python -B Tools/pc_support_loop.py --unity-live --port 8765 --no-ai`, enter Play Mode, trigger observation events, and verify receiver view, learner support and result linkage; inspect `observations.jsonl`, `f2-checkpoint.json` and `events.jsonl`. The smoke scene is not a substitute for the missing Fusion training scene. Do not run the Experiment Manager file-watcher against the same capture simultaneously. After local transcription engine/model approval and setup, run one stored WAV and preserve its actual transcript and ASR provenance. Quest/LAN testing needs a reachable non-loopback listener and network security setup; the current bridge is same-PC loopback only.

## 2026-12-17 environment recovery follow-up

Git refs and local scenes were inventoried; no recoverable training capture scene was found. To avoid overwriting existing scenes, a separate smoke scene is proposed, pending Unity Editor state confirmation. A selectable Windows/whisper.cpp ASR interface is implemented and covered by **540/540** Python tests. The environment inventory and pending steps are in [environment recovery](environment-recovery-20261217.md).

For PC session recovery, close the original server cleanly and start `python -B Tools/pc_support_loop.py --resume-folder "<session-folder>"`; verify the emitted `session_resumed` event and checkpoint status, then submit a new observation and confirm sequence continuity. Do not point resume at a folder still owned by a running session.

## 2026-12-17 update: Local Whisper and Unity smoke integration

- The user confirmed Unity Editor is closed and approved downloading whisper.cpp plus the multilingual small model. Existing assets were kept; the missing `Drone Training Capture.unity` was not recreated or overwritten.
- Added the separate desktop integration fixture `Assets/Scenes/SceneTokenIntegrationSmoke.unity`. It exercises a generic workbench with key-driven grab/move/rejected-attach/attach/release observations, the HTTP bridge, learner support view, and mentor receiver mirror. This is a transport/support smoke scene, not the original Fusion/Quest assembly scene.
- Installed official whisper.cpp b5907 CUDA runtime and `ggml-small.bin` under `%LOCALAPPDATA%\SceneTokenAudio\whisper.cpp\b5907`. RTX 2080 SUPER was detected as a CUDA device. No cloud or paid API was used.
- The PC support Session now starts one local whisper-server process per session, warms it up, sends Japanese WAV chunks to `/inference`, and stops the process on session shutdown. Recognized speech is appended as a Scene Token observation with local-ASR provenance, utterance id, audio SHA-256/duration, recognition timestamps/latency, and source/current state versions.
- End-to-end sample: `SceneTokenLogs/field-audio-20261125/training-voice.wav` (16 kHz mono PCM16, 2.50775 s) -> `ドローンアセンブリーアクティーは開催`. Warm CUDA recognition: 134.1 ms (audio real-time factor about 0.0536). Session startup including model/server warm-up: 1.64 s. Transcript was integrated as `kind=native`, `action=speech_transcript`, actor `learner`, source `whisper_cpp_local_asr`; Scene Token speech layer stores the recognized utterance with `start_s=1.75`, `end_s=2.00`. Confidence remains null because this route has no calibrated confidence output.
- Unity batch compile with pinned 6000.0.58f2 completed with exit code 0 and log reports successful exit. Unity EditMode tests were blocked: Unity reports `No valid Unity Editor license found` and exits with code 198 before producing test results. The fixture builder refuses to overwrite an existing scene, as intended.
- A full Python regression run initially exposed a malformed Japanese string literal in the new ASR test. The test was corrected to use an ASCII fixture phrase; the focused ASR token test then passed. The full suite is being rerun.
- Still requires a licensed interactive Unity Editor for PlayMode/scene wiring, Quest hardware for VR operation, a real microphone for live capture, and another device/network for remote two-party validation.

## Final verification addendum (2026-12-17)

- Full Python regression suite after repairing the ASR token test: **540/540 passed** (50.555 s).
- `py_compile` passed for `Tools/pc_voice.py`, `Tools/pc_support_loop.py`, and `Tools/tests/test_pc_support_loop.py`; `git diff --check` reported no whitespace errors (only existing LF/CRLF normalization warnings).
- The repeatable ASR flow starts/stops a per-session local whisper-server, and the saved WAV end-to-end path passed. This validates stored audio and localhost transport; live microphone streaming and multi-speaker timing remain unverified.
- Unity compile: **successful** with Unity 6000.0.58f2 (C# compilation 492.6 ms; batch exit success). EditMode runner: **not executed**, because this environment has no valid Editor license and Unity exited with code 198 before writing XML results. Interactive PlayMode, Quest, second-device networking and real microphone tests remain outstanding.
- Progress estimate (system only, excludes final research evaluation): Scene Token 95%, communication/realtime 90%, learner VR 62%, mentor support 72%, AI/audio/learning 65%; unweighted mean 76.8%, reported as **77% provisional**. The unverified Unity integration constrains the VR-side increase.

## 2026-12-17 voice streaming follow-up

- PC microphone input is sent as consecutive PCM16/16 kHz frames (the browser worklet emits 3,200-sample / 200 ms blocks). The local Voice route now performs RMS-based segmentation: configurable `SCENE_TOKEN_VAD_RMS_THRESHOLD` (default 420), three quiet frames to close (600 ms at 200 ms/frame), and a bounded 0.333 s pre-roll. Recognition remains asynchronous so work-state updates continue during inference.
- The initial Scene Token version is retained for the entire utterance even when new work observations advance the current version; a regression test covers this. A finalized transcript is still integrated into the latest token while preserving `speech_based_on_version` and `state_version_at_commit`.
- Resolved the 2.508 s vs 0.25 s discrepancy by making the clock meanings explicit. The speech layer's `start_s`/`end_s` are event-marker times on `observation_event_clock`; they are not claimed as VAD boundaries. The new `audio_capture_interval` records sample-clock offsets, sample count/rate, clip duration, first/last chunk receipt time, and states that VAD onset/offset is not calibrated.
- Continuous-chunk smoke: the 2.50775 s saved Japanese WAV was sent as 200 ms chunks with no explicit final-end flag, then followed by silence. VAD closed the segment and Whisper recognized `ドローンアセンブリーアクティーは開催` in 110.6 ms after warm-up. The captured clip was 40,000 samples (2.5 s); the quiet tail was excluded by VAD. Chunk injection was accelerated, so this is a segmentation/integration check, not a real-time microphone-rate measurement.
- The learner page now offers one explicit local `SpeechSynthesis` playback for each current approved support ID, disables replay of an ID already spoken, and rejects stale support versions. No external TTS service is used. Browser voice availability/playback and Unity/Quest playback are not runtime-verified here.
- The full Python suite now passes **541/541**. `node --check` passed for the mic/audio scripts and the inline support page script. Real microphone capture, live speaker attribution, browser audio playback, Unity TTS, two-device voice, and Quest remain manual/environment checks.
- Revised provisional progress: Scene Token 95%, communication/realtime 90%, learner VR 62%, mentor support 72%, AI/audio/learning 67%; unweighted mean **77.2%**, reported as **77%**. Only PC-side voice completeness increased; no credit is assigned for unverified microphone/Unity behavior.
# 2026-12-17 integration follow-up: keyed LAN sessions and duplex voice

The PC session now supports explicit LAN binding while retaining loopback as the default. `Tools/pc_support_loop.py --host 0.0.0.0 --advertise-host <PC-IPv4>` creates a per-session random key and prints keyed learner/expert URLs plus the Unity endpoint. Browser POSTs and Unity POSTs must carry the session key; pages require `?key=...`, the browser keeps the key when switching learner/expert views and requesting model assets. Requests from other Host values are rejected. This is plain HTTP and is intended for a trusted private LAN only; it does not provide TLS.

The session startup record also reports whether AI is enabled, whether the local Whisper server is ready, whether Unity live transport was requested, and whether audio relay is enabled. Every HTTP response includes a no-referrer policy so the key-bearing page URL is not sent as a referrer.

`Tools/Start-SceneTokenSystem.ps1` is the single entry point. For one-PC local use, run `./Tools/Start-SceneTokenSystem.ps1 -UnityLive`. For a second device, find the PC IPv4 address with `ipconfig`, then run `./Tools/Start-SceneTokenSystem.ps1 -Port 8765 -LanAddress <PC-IPv4> -UnityLive`. Keep the terminal open and use the printed learner/expert URLs. Configure Unity `SceneTokenHttpBridge.endpoint` to the printed endpoint and `accessKey` to the printed session key. The integration scene bridge creates a non-spatial AudioSource at runtime when none is assigned; the builder also configures one for newly generated fixtures. Unity polls the `listen` route for expert-role voice and plays PCM16 packets as scheduled short clips; each packet gets its own source so consecutive packets do not replace/truncate the clip already queued.

Audio transport remains independent from Scene Token transport. A voice message has the form `{"role":"learner|coach","version":"<source token version>","pcm":"<base64 mono PCM16>"}`. `/voice` relays it to the opposite role; `/listen` consumes that role's queue, and the receiver drops packets older than one second. The packet carries a source-state version and optional observed/selected part metadata. Voice is not silently converted to a Scene Token event by this transport; the separate ASR path performs that semantic integration.

The new `test_lan_mode_authenticates_clients_and_relays_audio_between_processes` test starts the session bound to `0.0.0.0` with a local advertised address, confirms page access without a key is denied and with a key is allowed, then launches separate sender/receiver Python processes for both learner-to-coach and coach-to-learner packets. This verifies the keyed HTTP/relay path and independent processes, not physical Wi-Fi/LAN reachability or packet-loss recovery. Latest complete Python suite: **542/542 passed** (53.305 s).

Representative emitted Scene Token fields in the PC fixture are: `schema=pc-support/1`, `session_id`, `clock_id`, `coordinate_frame`, `sequence`, `version`, `at_s`, `event`, `interval`, `previous`, `scene.points[]`, `scene.events[]`, `valid`, `tracking`, `forecast`, `attachments`, `rotation`, `speech`, `changes[]`, and `f2`. The F2 summary includes per-part `target_order` (`per_part_tail/256`), operation counts, complete/incomplete history coverage and chain digest, plus speech context/summary. The integrated transport form is `scene-token-integrated/1`, with `identity`, `layers.base`, `layers.history_summary`, `layers.on_demand_detail`, `layers.situation_dependent`, `extensions`, and `transport`. Speech capture metadata separately records PCM sample clock/duration and the work-observation clock/version; the two timestamps are not treated as interchangeable.

Progress estimates remain provisional: Scene Token 95%, communications/realtime 91%, learner VR 62%, expert support 72%, AI/audio/learning 68%, equal-weight mean **77.6%**. Only the PC communication/audio categories move by one point: LAN credential enforcement and duplex inter-process relay now pass automated checks. Unity voice playback is implemented but still unverified in PlayMode; physical LAN, microphone, Quest and two-device interaction remain pending.

Manual Unity sequence after the Editor license is available:

1. Keep the project on Unity `6000.0.58f2`, open `Assets/Scenes/SceneTokenIntegrationSmoke.unity`, and do not overwrite the missing original drone-training scene.
2. Start the PC session with `-UnityLive`; for a different machine, use the printed LAN endpoint and copy the per-session key to `SceneTokenHttpBridge.accessKey`.
3. Enter Play Mode; confirm the recorder starts, learner observations appear in the expert view, and the console has no bridge errors.
4. From the expert browser, send a short voice packet and confirm Unity plays it. Then check learner/expert web audio in both directions; Unity microphone uplink is not implemented yet.
5. Stop/restart the PC process and verify the intended resume folder before doing a resume run; disconnect/reconnect over actual Wi-Fi and verify snapshot recovery.

Remaining PC tasks are primarily system convenience and verification: a Unity microphone uplink if Unity is to be the learner audio source, and one full scenario test connecting observation, expert view, approved support, learner result journal, archived session and restart in a single run. Unity Editor license, Quest, real microphone, and actual second-device network tests are environment-dependent.

## 2026-12-17 follow-up: Unity mic uplink, ordered audio and integrated client flow

`SceneTokenHttpBridge` now has opt-in Unity microphone uplink. Set `transmitMicrophone=true` only after confirming permission and the selected device. It requests the platform microphone permission, reads the looping Unity microphone buffer, resamples/downmixes to 16 kHz mono PCM16, and sends 200 ms chunks as learner-role `/voice` packets. Speech recognition can be enabled separately with `recognizeMicrophoneSpeech`. A missing microphone, denied permission, stale Scene Token, queue overflow, and transport failure appear in `LastTransportError`; turning off the inspector flag stops the capture. Capture is disabled by default for privacy.

Each stream has a random `stream_id` and increasing packet `sequence`. Server retries of the same packet are acknowledged without a second relay, gaps are logged with `gap_before`, and queue delivery rejects expired packets and packets tied to an older Scene Token. Unity playback is a FIFO on one dedicated AudioSource, with per-stream duplicate detection, a bounded packet buffer, local stale-age rejection and an explicit gap warning. It does not create one AudioSource per packet or overlap clips intentionally. If playback falls more than one second behind or the buffer fills, it drops old packets and reports the condition.

When Unity speech is transcribed by the local ASR queue, the Scene Token speech event carries both clocks:

```json
{
  "speech_based_on_version": "<token version at first audio packet>",
  "state_version_at_commit": "<current token version when ASR completed>",
  "audio_capture_interval": {
    "clock": "pcm-sample-clock/16000-hz",
    "sample_count": 8000,
    "sample_rate_hz": 16000,
    "client_source": {
      "clock": "unity-microphone-sample-clock/16000-hz",
      "observation_clock_id": "<unity session>/unity-monotonic",
      "start_sample": 0,
      "end_sample": 8000,
      "start_observed_at_s": 0.0,
      "end_observed_at_s": 0.5,
      "mapping": "chunk-read-completion; mic-to-observation offset uncalibrated"
    }
  }
}
```

The PC capture sample clock is exact for the WAV bytes. Unity's `observed_at_s` is the time the chunk was read, while the hardware microphone sample clock offset is explicitly uncalibrated. The two are preserved as separate sources rather than presented as a precision-synchronized interval.

The live `forecast` is now `scene-token-forecast/1`, with `status`, `as_of_sequence`, source basis, `delivery="expert_reference_only"`, `automatic_instruction=false`, and a list of predictions. Each candidate contains its value, historical sample count, historical majority share, uncertainty band, basis and evidence event ID. The expert browser displays the candidate summary; no candidate is automatically delivered to the learner. The majority share is a descriptive frequency, not a calibrated probability.

New automated integration checks cover duplicate voice retry, packet gap visibility, preservation of microphone source-clock metadata through the ASR transcript, and separate learner/expert processes completing observation → manual support → support polling → attachment outcome in one LAN-keyed Session. The integrated receiver subprocess is asserted stopped after Session shutdown. Latest Python suite: **545/545 passed** (54.319 s). Python compile, PC audio JavaScript, inline support-page JavaScript, and startup PowerShell parsing pass.

Unity `6000.0.58f2` batch script compilation completed successfully with no C# compiler errors. EditMode and PlayMode test invocations were attempted separately, but Unity exited with code 198 and produced no results XML: the available license has no `com.unity.editor.headless` entitlement (`No valid Unity Editor license found`). No license change or bypass was attempted. Microphone capture and scheduled playback therefore remain implemented and compile-verified, not PlayMode/device-verified.

The unified Python server was started directly with `--no-ai --port 0` and printed a local session URL plus `ai_enabled=false`, `whisper_ready=false`, `unity_live=false`, `audio_relay=true`. The PowerShell launcher parsed successfully, but direct invocation was blocked by the machine's PowerShell execution policy; that policy was left untouched. The PTY did not deliver Ctrl+C to the native process, so the exact spawned server and integrated-receiver child were stopped by PID; a follow-up process listing confirmed neither remained. Graceful Session shutdown is also asserted in the passing independent-client integration test, but an interactive PowerShell Ctrl+C shutdown was not verified in this environment.

Updated provisional estimates: Scene Token 95%, communications/realtime 92%, learner VR 62%, expert support 72%, AI/audio/learning 69%, equal-weight system mean **78.0%**. The communications and AI/audio increments reflect the new sequence/clock handling, forecast contract and PC end-to-end tests; learner VR stays unchanged because the new microphone path has not run in PlayMode. Physical LAN, Unity/Quest, real microphones, and device speakers still require user-side checks.

Before opening the project in the Editor, preserve any current work and keep Unity at 6000.0.58f2. Open `Assets/Scenes/SceneTokenIntegrationSmoke.unity`, start `./Tools/Start-SceneTokenSystem.ps1 -UnityLive`, set the bridge endpoint/access key when using LAN mode, then set `transmitMicrophone` and `recognizeMicrophoneSpeech` on the bridge component and press Play. Confirm OS microphone permission, `LastTransportError`, and the PC session's transcript/audio state. For Quest, verify the Android microphone permission in the built app and use the same LAN endpoint/key. Unity mic uplink is intentionally opt-in.

## 2026-12-17 PC integration closeout

- Added `Tools/pc_system.py` as a PowerShell-policy-independent Python entrypoint. It starts the same existing Session/Voice/Whisper/integrated receiver components, prints the learner/expert/Unity URLs and readiness flags, and closes the owned child processes in `finally` on Ctrl+C. The legacy `pc_support_loop.py` resume entrypoint no longer sends the archived synthetic observations twice.
- Voice has explicit `conversation` and `support` kinds. Conversation remains eligible for delivery for 3 seconds after a source-state change; old spatial metadata is removed and audio is played centrally. State-bound support audio has a 5-second queue lifetime and is discarded if its source Token version is no longer current. The browser expert UI can choose the kind. Unity applies the same stale-version distinction. The bounded queues and sequence dedup/gap reporting remain.
- Added regression tests for both audio policies, managed startup/shutdown and process cleanup, restart/resume with sequence continuity/no duplicate archive append, and one deterministic same-Session speech→ASR event→AI candidate→expert approval→work outcome→history→restart flow. ASR text is mocked in this regression: this verifies integration plumbing, not actual microphone/Whisper recognition.
- Full automated suite result and current estimates are recorded in `pc-system-integration-closeout-20261217.md`. Unity PlayMode/Quest, physical microphones, and physical LAN reconnection remain device-side checks.

## 2026-12-17 actual local Whisper + Ollama integration and audio-context check

`Tools/verify_pc_whisper_ollama_support.py` used the installed whisper.cpp CUDA small model and local Ollama models in one `SceneTokenSystem`-managed Session. Input `SceneTokenLogs/field-audio-20261125/training-voice.wav`: 2.50775 s / 16 kHz / mono / PCM16; transcript `ドローンアセンブリーアクティーは開催`; Whisper 131.16 ms. Ollama selected `check_socket` in 2.443 s from observed rejection event `/12`. Candidate `取付先を一緒に確認しましょう。` was approved; attachment result event `/14` was `attached_after_approval` (`causal_effect=not_established`). The final `pc-support/1` Token was sequence 16 with one grab, attach and release, a complete event-coverage digest and speech evidence. A real-model Session resume restored the checkpoint at sequence 16, the transcript, and one support-history entry. Full run record: `SceneTokenLogs/pc-loop-20261217-145851-363767/real-whisper-ollama-integration.json`. WAV replay used a synthetic observation timeline and is not a live microphone clock check.

Support audio now carries its active support ID and source sequence. If its Token version advanced while queued, the server accepts it only when the same support record remains and intervening observations are pose-only for the target part; position is cleared/refreshed. A work operation, failure, speech/stage change or replacement support invalidates it. Browser-scheduled speech applies the same pose-only rule; Unity accepts a server compatibility mark for the version returned with that voice packet. Automated tests verify pose-only preservation and release invalidation. Unity playback remains unverified in PlayMode.
