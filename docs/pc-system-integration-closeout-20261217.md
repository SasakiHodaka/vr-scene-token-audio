# PC integration closeout and field handoff (2026-12-17)

This closes the current PC implementation pass. It is an integration check, not a research comparison. Unity/Quest, physical microphones, and a second physical device remain environment checks.

## Single-command PC session

Start the integrated runtime from the project root:

```powershell
python -B Tools/pc_system.py --port 8765 --no-ai
```

`pc_system.py` owns the `Session` lifecycle in one Python process. The session starts the HTTP support server, voice/ASR service, and the integrated receiver child. It prints a JSON launch record containing learner/expert URLs, the Unity endpoint, feature readiness, and the session folder. Startup performs a bounded 1.5-second local Ollama `/api/tags` probe and reports whether both configured local models are present; `--no-ai` skips that probe. `Ctrl+C` runs the same cleanup path as normal shutdown. Omit `--no-ai` to enable the configured local Qwen path. Use `--unity-live` when Unity will supply observations instead of the PC demonstration fixture. `Start-SceneTokenSystem.ps1` remains available, but this Python entrypoint does not depend on PowerShell script execution policy.

Resume a stopped session using the folder printed at startup:

```powershell
python -B Tools/pc_system.py --port 8765 --no-ai --resume-folder "<session-folder>"
```

LAN mode is explicit and uses the session access key over plain HTTP. Keep it on a trusted private network:

```powershell
python -B Tools/pc_system.py --host 0.0.0.0 --advertise-host "<PC-IPv4>" --port 8765
```

Do not resume a folder while its previous process is still running. The server replays the observation archive and checkpoint once; the launcher avoids sending the synthetic starter observations a second time. `--unity-live` creates `<session-folder>/unity` for receiver/support artifacts and waits for Unity observations.

## Audio delivery and time policy

`/voice` carries audio PCM16 separately from Scene Token semantic updates. Every packet has a speaker role, stream id, monotonically increasing sequence, and source Token version. Retries with an already accepted sequence are idempotent; a sequence gap is logged. Audio remains a bounded queue (24 packets per receiver); queued frames have a short local freshness limit.

| Kind | Validity after work-state changes | Spatial target |
|---|---|---|
| `conversation` (default) | Delivered if received within 3 seconds, even if the current Token version advanced | Removed when its source version is old; play centrally |
| `support` | Delivered within 5 seconds while the same support ID remains current and intervening events are position-only for its target | Preserved across a target-pose update; location is refreshed/cleared. A new operation, stage/failure/speech event, changed target, or superseding support invalidates it |

The expert browser has a send-kind selector and includes the active support ID. The learner browser and Unity microphone send ordinary conversation. If a support packet's exact Token version advanced, the server checks its source sequence through the current observation archive: only position/pose updates for the same support target are compatible. It refreshes playback context and marks `state_compatible`; changed work or support identity is rejected. Unity accepts that server compatibility mark only for the version reported by the same receive response. Unity additionally limits the local playback queue to 1 second; this is a queue-age bound after receipt, separate from the server's message lifetime. Both browser and Unity use one ordered playback path per listener and cap queued packets; repeated sequence numbers are ignored. ASR still retains the source version at utterance start and separately records the current version when the transcript is committed. PCM sample time and work-observation time have separate clock identifiers; their offset is explicitly uncalibrated.

## PC integration regression exercised

The deterministic regression uses mocked ASR text and an injected rule inference function. It executes speech event, candidate, approval, outcome/history, shutdown and checkpoint resume in one Session. A separate real local integration was run below. Support-voice regression now also verifies that target pose-only updates preserve an approved instruction and that an intervening release invalidates it.

The actual CLI was launched with `--port 0 --no-ai` and returned a live loopback URL with `integrated_receiver=true`, `audio_relay=true`, `whisper_ready=false`, and `unity_live=false`. This terminal session did not pass Ctrl+C through to the process; the exact launcher/receiver PIDs started for this check were stopped and a process listing confirmed neither remained. Graceful `SceneTokenSystem.close()` cleanup and child exit were separately exercised by the automated lifecycle test. The CLI's interactive Ctrl+C path was therefore not directly exercised here.

## Real local Whisper + Ollama integration (2026-12-17)

`Tools/verify_pc_whisper_ollama_support.py` ran the saved 16 kHz mono PCM16 `SceneTokenLogs/field-audio-20261125/training-voice.wav` through the session-owned CUDA whisper.cpp server and local Ollama in the same Session. This is saved-WAV replay, not a live microphone. The WAV SHA-256 is `d4bfa6b856cf090e6b2044a24bf6d2c96d36bc33e26b5611fbca61b0e63afcb8`; duration 2.50775 s; actual Japanese transcript was **「ドローンアセンブリーアクティーは開催」**. Whisper took **131.16 ms** after the server's startup warm-up. The replay clock mapping is explicitly synthetic and not calibrated to wall-clock or a live mic.

Local Ollama preflight was `ready`; models were `qwen3:4b` (reviewer, digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`) and `qwen2.5-coder:7b` (also required by local doctor). On an observed `attachment_rejected` for `magnetic-leg` at event `/12`, the actual local AI returned **`check_socket`** in **2.443 s**. The recorded candidate was `origin=local-ai`, text **「取付先を一緒に確認しましょう。」**, evidence event `/12`; expert decision was `approve`. The learner's subsequent `attach` event was `/14`; outcome was `attached_after_approval`, while `causal_effect` correctly remains `not_established`.

Final Token: `schema=pc-support/1`, session `48a27f627f5548ddaccde695d4eadde9`, sequence 16, version `be428de43c2907d574eedd18dc5b2a1ab5e552419b96a6f950f85a9802906c64`. F2 records `grab=1`, `attach=1`, `release=1`, one failure, complete-session coverage through sequence 16, and the target-order evidence tail. The full Token, model/Whisper paths, inference log, candidate, approval, outcome and restart record are in `SceneTokenLogs/pc-loop-20261217-145851-363767/real-whisper-ollama-integration.json`. The same Session was then restarted with real Whisper and AI enabled: `checkpoint_restored`, sequence 16 restored, speech restored, one support-history case restored. Both Session-owned Whisper servers were stopped on orderly cleanup; the pre-existing Ollama service was left running.

The actual integration result was **complete**. This settles the outstanding PC-only real-ASR/real-AI integration check. The pose-only support-audio compatibility and work-change invalidation tests passed. Normal close, archive resume, and injected failure immediately after all session children start also verify cleanup. The final full suite passed: **551/551**.

For a real configured local Whisper run, set `SCENE_TOKEN_ASR_BACKEND=whisper.cpp`, `SCENE_TOKEN_WHISPER_CPP`, `SCENE_TOKEN_WHISPER_SERVER`, and `SCENE_TOKEN_WHISPER_MODEL` in the same shell before starting. The launch record reports `whisper_ready`; false means the run is not using the local Whisper server. The tested regression's mocked transcript must not be reported as an actual recognition result.

## Scene Token contract summary

The current candidate schema is `scene-token-integrated/1`. Its envelope identifies Token/session/clock/coordinate frame/sequence/source, and the transport identifies snapshot/update/delta/checkpoint, base and missing-observation state. Four layers have separate responsibilities:

| Layer | Contents and acquisition/send rule | Retention and unknown handling |
|---|---|---|
| `base` | Current observed part/pose/attachment state and process/catalog references; send a full snapshot initially or at checkpoint, then changed state | Complete snapshot replaces the layer. Missing observations stay `not_acquired`; they do not mean false or unattached |
| `history_summary` | Event order/scope, counts, latest/previous event, bounded operation tails; update from new observations and send in deltas/checkpoints | Per-part order tail defaults to 256. Counts carry coverage and event-chain digest. Incomplete or unknown scope cannot be described as complete history |
| `situation_dependent` | Failures/rejections, stalls, speech context, support status/outcome, relations, forecasts; send when the related event/state changes | Keep evidence event ids and distinguish observed facts from AI inference/prediction. Forecast is expert-reference-only, never automatic instruction |
| `on_demand_detail` | Full event rows, longer-range evidence text and external references; retrieve only when a request needs it | Archive is separate from the compact Token. Mark `not_acquired`, `unavailable`, or failed retrieval rather than inventing details |

Observation time follows the source clock and sequence. `generated_at` is separate and may be `not_acquired`. Speech records source microphone sample indices/rate/duration and its observation-clock mapping separately. Root `version` fingerprints the current PC support Token; integrated `identity.token_id` identifies the integrated representation. Delta is accepted only against its declared base; missing/expired base or session change requires a full snapshot/checkpoint. Checkpoint carries current state, bounded history tail/counts, and resume identity. The `pc-support/1` runtime projection has additional convenience fields; the candidate four-layer envelope remains the cross-client contract.

Representative real fixture shape (identifiers shortened; fields shown are emitted fields, not a fabricated schema):

```json
{
  "schema": "pc-support/1",
  "session_id": "<session>",
  "clock_id": "simulation-clock",
  "sequence": 7,
  "version": "<sha256>",
  "event": {"kind":"operation","action":"grab","object_id":"magnetic-leg","event_id":"<session>/7","actor_id":"learner"},
  "f2": {
    "schema":"scene-token-f2-operations/2",
    "target_order_scope":"per_part_tail/256",
    "target_order":{"magnetic-leg":{"targets":[null],"evidence_ids":["<session>/7"],"range":[7,7]}},
    "operation_counts":{"grabs_by_part":{"magnetic-leg":1},"coverage":{"scope":"complete_session","complete":true,"from_sequence":1,"through_sequence":7}},
    "speech_context":{"held_parts":{"magnetic-leg":"<session>/7"},"latest_rejection":null}
  },
  "forecast":{"schema":"scene-token-forecast/1","status":"insufficient_history","as_of_sequence":7,"delivery":"expert_reference_only","automatic_instruction":false,"predictions":[]},
  "speech":{},
  "changes":[[7,"<session>/7","grab","magnetic-leg"]]
}
```

An integrated envelope adds `identity`, `layers.base`, `layers.history_summary`, `layers.situation_dependent`, `layers.on_demand_detail`, `extensions`, and `transport`.

## Unity / Quest / physical network handoff

1. In Unity Hub, activate the installed project license; use the repository-pinned Unity `6000.0.58f2`. Do not switch versions to work around licensing.
2. Open `Assets/Scenes/SceneTokenIntegrationSmoke.unity`. Confirm `SceneTokenHttpBridge`, `PcReceiverView`, recorder/adapter references, one camera, and one light. This is a smoke scene, not a restoration of the original drone-training scene.
3. Start the PC service with `python -B Tools/pc_system.py --port 8765 --unity-live --no-ai`. For a different headset/device, bind LAN explicitly and set the printed `unity_endpoint` and session key on the bridge. Keep the endpoint on a trusted LAN.
4. Enter Play Mode. Confirm bridge status changes from waiting to connected, trigger a grab/move/mount/rejection, and verify receiver sequence/version and part pose update. Have the expert select a target and send a guide; confirm highlight/pose hint, then complete the task and verify support result association.
5. Enable microphone transmit only after confirming permission and consent. Speak a short phrase, verify upload sequences advance and the PC events contain `speech_transcript`, `audio_duration_s`, `audio_capture_interval.client_source`, `speech_based_on_version`, and `state_version_at_commit`. Test conversation while work observations advance; it should play centrally rather than be dropped. Send a state-bound support audio packet, advance the work state before playback, and confirm it is dropped.
6. On Quest, repeat after confirming microphone permission and audio route. On a second PC, open the learner/expert URLs from the launch record. Stop/restart the service, resume the printed folder, and verify restored sequence and new observations. For physical network recovery, briefly disconnect/reconnect the LAN and confirm the receiver asks for/reapplies a full checkpoint after a missing delta.
7. Stop with `Ctrl+C`; verify the terminal returns and no `pc_system.py` or `scene_token_integrated_receiver.py` process remains. Inspect `observations.jsonl`, `events.jsonl` (including persisted support/outcome events), `f2-checkpoint.json`, and the generated `unity` artifacts. A clean PC test does not substitute for these device checks.

Expected launch features include `integrated_receiver: true`, `audio_relay: true`, `unity_live` matching the chosen mode, and `whisper_ready` only when the local recognizer is ready. In the Unity inspector, a missing endpoint/session key, disabled microphone permission, stale support, receiver sequence gap, and server availability are surfaced through the bridge status/`LastTransportError`. The exact Unity UI remains to be confirmed in Play Mode.

## Status at closeout

- PC implemented and testable: Python single-command lifecycle, resumable session restore, role/session audio relay, sequence dedup/gap reporting, ordinary-vs-support expiry, browser kind selection, deterministic speech-to-support-outcome integration, four-layer Token contract and device handoff steps.
- Implemented but not device-verified: Unity mic uplink, Unity ordered playback, live Unity observation/3D restore/support display, LAN clients, actual local Whisper server readiness.
- Still needs user environment: Unity license and Play Mode, Quest, physical microphones/speakers, a second physical device, real LAN disconnect/reconnect. There is no evidence from the mocked ASR regression that a new real utterance was recognized in this run.

## Progress estimate

| Development area | Estimate | Basis |
|---|---:|---|
| Scene Token structure | 95% | Four-layer contract, incremental history/checkpoints; live Unity source timing and final retention policy remain |
| Communication/realtime | 94% | Delta/resync/session lifecycle, pose-compatible support audio and invalidation tests; physical LAN recovery remains |
| Learner VR | 62% | Unity mic, observation, support/guides implemented; Play Mode/Quest remain |
| Expert support | 74% | Real PC AI candidate/approval/outcome and session restore; Unity 3D support workflow remains unverified |
| AI/audio/learning | 73% | Real saved-WAV Whisper and Ollama candidate integrated in one resumed Session; live mic and reliability remain |

Equal-weight estimate: **79.6%** (about **80%**). This is an implementation/verification status estimate, not remaining labor or final research evaluation.
