# Unity scene and Japanese ASR environment recovery — 2026-12-17

## Findings

- `git log --all -- Assets/Training/Scene/Drone Training Capture.unity` returned no history, and the only local branch is `main` (with `origin/main` and an archived audio-observation branch). The expected scene is not tracked on those refs.
- The project has six scenes under `Assets/Scenes`: audio/network previews, `LocalResearchPreview`, and `SceneTokenTest`. None is named or configured as the Drone Training Capture scene. Existing assets contain no Drone/Fusion assembly prefabs or `AssemblyCaptureRecorder`; the capture adapter under `Integrations/UnityCapture` is an integration source, not a scene asset in `Assets`.
- Unity 6000.0.58f2 is installed and matches `ProjectSettings/ProjectVersion.txt`. No Unity process or MCP-connected Editor was visible to this session. Since the Unity workflow warns that sandboxing can hide an open Editor, do not generate or change a scene until the user confirms the Editor is closed. If closed, add a separate integration-smoke scene, retaining the existing scenes and avoiding an inaccurate replacement for the missing Fusion training scene.
- Windows `System.Speech` Japanese recognizer is unavailable (`No recognizer of the required ID found`). Python 3.14 has no installed `faster_whisper`, `whisper`, `vosk`, `transformers`, `torch`, or `speech_recognition`; there is no `whisper-cli` on PATH. Existing WAV clips are present, but no local Japanese ASR engine/model is installed, so no new transcript can honestly be reported yet.

## ASR backend interface prepared

`Tools/run_scene_token_session.py::asr_command(culture)` now selects a local backend using `SCENE_TOKEN_ASR_BACKEND`:

- `windows` (default): existing PowerShell/System.Speech route.
- `whisper.cpp`: local CLI route through `Tools/Invoke-SceneTokenWhisperCppAsr.ps1`.

For whisper.cpp set `SCENE_TOKEN_WHISPER_CPP` to the executable and `SCENE_TOKEN_WHISPER_MODEL` to a multilingual model file. The adapter accepts the existing WAV bytes on stdin, uses Japanese language selection, emits transcription text only, and removes its temporary WAV. No cloud or paid endpoint is used. Both backend command selection and missing configuration have unit tests. A binary and model have not been downloaded or installed.

Finalized learner/coach transcript observations identify the backend as `windows_local_asr` or `whisper_cpp_local_asr`; actor, utterance boundaries, WAV digest and duration stay attached. Confidence remains `null` where the backend does not provide a calibrated confidence value.

## Current verification

- Focused dialogue/ASR tests: **10/10 passed**; PC support/voice tests: **39/39 passed**.
- Current full Python suite: **540/540 passed** after adding backend provenance coverage.
- Scene creation and Unity compile/Play Mode are **pending the user's Editor-state confirmation**; Unity license and project version were not changed.
- Real Japanese recognition: **not run**, because neither the Windows recognizer nor a local Whisper binary/model exists. User authorization is needed before requesting an escalated download/install of local runtime assets.

## Next actions

1. After confirmation that Unity Editor is closed, create a new `Assets/Scenes/SceneTokenIntegrationSmoke.unity` with a camera, directional light, recorder, `SceneTokenWorkSupportView`, `SceneTokenHttpBridge`, and `PcReceiverView` using Unity Editor APIs. Do not name it Drone Training Capture or claim it restores the missing training scene. Validate its component references and compile with the pinned Editor.
2. Once the user approves local downloads, install a local whisper.cpp Windows build and multilingual Japanese model into a project-local runtime/cache, transcribe one existing WAV, and record the exact transcript or failure. Keep audio/ASR provenance and timestamp in the transcript event; empty recognition remains `not acquired`.
3. Run the full Python suite and Unity EditMode/PlayMode suites after the environment changes; document hardware-only Quest/microphone/two-device checks separately.

## Actual implementation and verification update (2026-12-17)

Unity Editor closed was confirmed by the user. The official whisper.cpp b5907 CUDA release and multilingual small model are installed in the per-user local cache. SHA-256: runtime archive `0ac127220f4f2f97b93a183327a67d177cdb8d755f0d5c91b56fda7196eff77`; model `1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b`. The running backend identified NVIDIA GeForce RTX 2080 SUPER.

A real WAV was sent through the local PC support session and Whisper HTTP server: duration 2.50775 s, Japanese output `ドローンアセンブリーアクティーは開催`, ASR latency 134.1 ms warm, backend `whisper.cpp`, CUDA requested. The Scene Token contains `speech_transcript` evidence, speaker `learner`, source `whisper_cpp_local_asr`, utterance id, SHA-256, duration, timestamps, latency, `speech_based_on_version`, and `state_version_at_commit`. No paid API was used.

A separate `SceneTokenIntegrationSmoke.unity` scene now exists. It does not overwrite/claim to restore the missing Fusion scene. Pinned Unity 6000.0.58f2 batch compilation exited successfully. Unity Test Runner could not run because the installed Editor has no valid license in this environment (exit 198); PlayMode and hardware checks remain pending.
