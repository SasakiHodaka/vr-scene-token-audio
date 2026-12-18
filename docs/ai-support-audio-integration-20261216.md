# AI support and speech integration pass — 2026-12-16

## PC system path

```text
Learner browser / PC workbench
  part operation ─────────────────────────────────────────────┐
  microphone → 16 kHz mono PCM chunks → localhost /voice      │
                                      ├─ PCM duplex to coach  │
                                      └─ optional Windows ASR │
                                           finalized transcript│
                                           + speaker + hash   │
                                           + duration         │
                                                              ↓
                                         integrated Scene Token
                                         snapshot / delta / checkpoint
                                                              ↓
Independent receiver → restore + shared interpretation → local Qwen3
                                                      ↓ validated fields
                                                Japanese candidate renderer
                                                      ↓
Expert browser → inspect evidence → approve / edit / reject / direct-send
                                                      ↓
Learner browser ← approved text/audio hint ← support record
                                                      ↓
Next Token records the observed work result (causality not inferred)
```

This run is PC browser and synthetic-workbench validation. The mic/ASR route is wired and unit-tested with a mocked transcript; physical microphone capture and live Windows ASR were not exercised. Unity, Quest, two-device networking, and human support efficacy remain unverified.

## AI change and live output

Free-form sentence generation previously produced a truncated completion in a direct local Qwen3 call. It could also echo the learner's utterance. The live path now asks for a compact constrained classification and checks its fields against observed facts. The system renders the candidate text from validated fields; the model cannot author a cause or a direct assembly instruction.

Actual integrated run, requested local model `qwen3:4b`:

```json
{
  "target": "magnetic-leg",
  "problem": "attachment_rejected",
  "cause": "unknown",
  "missing": "position_or_orientation",
  "action": "clarify"
}
```

The UI displayed:

> 脚のboard-slotへの取付拒否を確認しました。位置と向きのどちらを確認しますか？

Evidence IDs were the observed utterance, grab, and rejection events (`.../12`, `.../7`, `.../9`). The expert browser showed `local-ai-structured`, the structured fields, and evidence before approval. The learner received the approved hint and then attached `magnetic-leg` to `leg-socket`. The next integrated Token recorded `attached_after_approval` and `causal_effect: not_established`.

Screens captured during the live localhost session:

- Expert candidate and evidence: `pc-ai-structured-candidate-20261216.png`
- Learner approved hint: `pc-ai-structured-learner-hint-20261216.png`
- Learner after attachment: `pc-ai-integrated-final-state-20261216.png`

The raw inference, fact, approved hint, and final integrated projection from a reproducible PC smoke run are in `pc-ai-support-live-smoke-20261216.json`.

## Initial AI-0…AI-5 context probe

One synthetic development scenario, one local `qwen3:4b` inference per condition, same system prompt and constrained output schema. Gold labels were applied after each response and were not sent to the model. User JSON input bytes exclude the shared model prompt/schema. This is a pipeline probe, not an accuracy estimate.

| Condition | Exact fields correct (target, problem, cause) | Input JSON | Wrapper time | Model output: target / problem / cause |
|---|---:|---:|---:|---|
| AI-0 speech only | 2/3 | 82 B | 468 ms | magnetic-leg / unknown / unknown |
| AI-1 + current state | 3/3 | 164 B | 505 ms | magnetic-leg / unknown / unknown |
| AI-2 + operation summary | 2/3 | 241 B | 487 ms | magnetic-leg / none / unknown |
| AI-3 + observed rejection | 3/3 | 362 B | 395 ms | magnetic-leg / attachment_rejected / unknown |
| AI-4 + detail event | 3/3 | 496 B | 443 ms | magnetic-leg / attachment_rejected / unknown |
| AI-5 all supplied observations | 3/3 | 566 B | 425 ms | magnetic-leg / attachment_rejected / unknown |

The utterance-only model selected `magnetic-leg` without observed target evidence, and AI-2 incorrectly classified the rejection as `none`. The situation-dependent rejection made the issue correctly identifiable. The detail supplied no observed cause, so adding it did not justify a cause claim. The same single case and fixed schema limit interpretation; the conditions are not independent samples.

Full request/response artifact: `pc-ai-context-probe-20261216.json`.

## Speech path

- `pc_audio.js` captures browser microphone audio with `getUserMedia`, converts it to 16 kHz mono PCM, and sends bounded chunks to `/voice`. The other role receives PCM through `/listen`.
- With “端末内で日本語認識” enabled, `pc_voice.py` finalizes the utterance and calls the existing local Windows Japanese ASR command.
- A recognized transcript now goes through `Session.commit_asr_transcript`: it is appended as observed speech-start/end/transcript events, attributed to `learner` or `coach`, tagged `windows_local_asr`, includes audio SHA-256 and duration, and is sent through the same integrated-token path. Confidence remains unknown because the current ASR command does not expose a confidence score.
- Only learner speech triggers the learner-question interpreter. Coach speech is recorded but is not misclassified as a learner question. The expert can already send a direct written instruction with the browser's `直接送信` control.

Automated tests mock the recognizer to verify learner/coach attribution and integrated-token delivery. PCM duplex and existing direct-support tests also pass. No raw microphone audio is persisted by this path; this run used simulated typed speech in the browser demo.

## Code changes and verification

- `Tools/pc_live_context.py`: constrained structured classification; validate target/problem/cause/missing/action; render a grounded Japanese clarification from accepted fields.
- `Tools/pc_support_loop.py`: label structured AI separately from rule fallback, retain structured analysis and errors, commit ASR transcript to the common Token stream.
- `Tools/pc_voice.py`: finalize ASR and hand accepted transcripts to the session event pipeline.
- `Tools/scene_token_integrated.py` and `Tools/scene_token_interpreter.py`: only learner transcript events trigger learner-question resolution.
- `Tools/compare_pc_ai_context.py`: reproducible local AI-0…AI-5 probe.
- `Tools/tests/test_pc_support_loop.py`: structured-output, model-error fallback, and learner/coach transcript routing regressions.

Full Python suite after changes: **504 tests passed** (`python -X utf8 -m unittest discover -s Tools/tests`).

Verified: local Qwen structured interpretation on one live PC-simulated session; expert approval; learner hint; observed attachment result; browser rendering; mock-ASR transcript insertion; all automated tests.

Unverified: physical microphone capture and Windows ASR end-to-end, real spoken interaction quality, two-device audio/Token networking, Unity/Quest integration, human acceptance, and causal effect of support.
