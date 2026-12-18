# AI context comparison on the 12 development scenes — 2026-12-16

## Protocol

Ran local `qwen3:4b`, temperature 0, once per scene and information condition: 12 × 6 = 72 requests. The request shared one system prompt and constrained output schema. It received only projected observations; case ID, scenario name, task query, and gold answer were excluded. Results were scored after inference. This is author-created synthetic development data, not an independent or human evaluation.

`AI-0` uses speech only. `AI-1` adds current state; `AI-2` adds history; `AI-3` adds situation-dependent information; `AI-4` adds detail events; `AI-5` uses all observations available in the fixture. The fixture has no separate observations outside those four layers, so AI-4 and AI-5 have identical inputs here. AI-4 is a pre-projected local fixture response, not a live HTTP detail retrieval.

## Results

| Condition | Input JSON, total across 12 | Mean input tokens/request | Median wrapper time | Design-answerable cases | Target correct | Problem correct | Action correct | Exact 4-field matches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| AI-0 | 520 B | 93.8 | 673.0 ms | 0 | — | — | — | 0 |
| AI-1 | 602 B | 100.7 | 594.7 ms | 2 | 2/2 | 0/2 | 1/2 | 0/2 |
| AI-2 | 1,145 B | 113.8 | 625.5 ms | 5 | 3/5 | 0/5 | 1/5 | 0/5 |
| AI-3 | 2,162 B | 137.2 | 620.2 ms | 10 | 6/10 | 1/10 | 2/10 | 0/10 |
| AI-4 | 2,809 B | 153.4 | 636.4 ms | 11 | 8/11 | 1/11 | 2/11 | 0/11 |
| AI-5 | 2,809 B | 153.4 | 612.0 ms | 11 | 8/11 | 1/11 | 2/11 | 0/11 |

“Design-answerable” uses each scene's minimum-layer annotation, not the number of cases the model happened to answer. Cause labels in the fixture do not specify physical causes, so the correct cause field is `unknown`; this does not measure cause-diagnosis ability. Times are one local-model run per request and have no repeated-trial interval. JSON bytes are not model-token counts or transport bytes.

Scoring limitation: the model was not given the per-case task query because some query fields contain answer-valued facts (for example, the required part or expected order). The answerable denominator comes from the deterministic query-specific fixture, while model prompting was generic situation interpretation. Therefore these field counts are diagnostic and are not a strict support-task accuracy estimate. Future AI evaluation needs a separately authored, label-blind task instruction and AI-specific adjudication that does not depend on hidden query values.

The model did not achieve a correct four-field result in any design-answerable scene. In under-provisioned conditions, unsupported target/problem assertions fell from 11 in AI-0 to 6 in AI-1, 5 in AI-2, and 0 in AI-3 through AI-5 under the post-hoc grounding check. No gold-ambiguous case received an appropriate `abstain` action. These are development observations; the fixed layer thresholds and model output schema limit interpretation.

## Actual example: S03 position offset

AI-3 request (actual projected input):

```json
{"base":{"observed_at_s":6.0,"parts":{"magnetic-leg":{"position_m":[0.3,0.1,0.2]}}},"history_summary":{},"situation_dependent":{"relations":{"target_positions_m":{"magnetic-leg":[0.36,0.1,0.2]},"evidence_ids":["S03/e-position"]}}}
```

Actual model response:

```json
{"target":"magnetic-leg","problem":"position_misaligned","cause":"unknown","action":"no_action","evidence_ids":"S03/e-position"}
```

It identified the target, measured mismatch, and evidence, and correctly left the physical cause unknown. Its action `no_action` was wrong for the expected grounded guidance. This shows the current gap is not only observation extraction; the decision field remains unreliable.

For S10's unresolved multiple targets, AI-3 returned `target=speech`, `problem=ambiguous_target`, but `action=no_action` instead of abstaining. For S11, AI-4 returned `target=gear-C` but labeled the past attachment query as `attachment_rejected`; additional details did not reliably disambiguate the task.

## Unity and speech connection checks

An existing 23-record `unity_pc_automation` observation capture was replayed through `unity_observation_pipeline.produce` and the existing `scene_token_integrated.from_unity_packet` adapter. The final frame (index 5) validated as `scene-token-integrated/1`, 26,902 B. The actual token identifies `coordinate_frame=unity_world`, sequence 23, and contains position/event evidence. This is a saved PC automation capture, not a live Editor session, Quest operation, two-device network, or human task.

An existing recorded WAV and recognized JSON have matching SHA-256 (`d4bfa6b856cf090e6b2044a24bf6d2c96d36bc33e26b5611fbca61b0e63afcb8`). No new recognition was run: Windows PowerShell denied loading `Tools/Invoke-SceneTokenWindowsAsr.ps1` under the current execution policy. The policy was left unchanged. Thus real-time microphone/ASR integration remains unverified in this pass.

## Artifacts and reproduction

- Runner: `Tools/compare_pc_ai_context_cases.py`
- Regression tests: `Tools/tests/test_compare_pc_ai_context_cases.py` (7 passed)
- Raw inference outputs: `docs/pc-ai-context-cases-dev-v1.json`
- Corrected post-hoc scoring (outputs unchanged): `docs/pc-ai-context-cases-dev-v1-scored.json`
- Unity capture-to-integrated-token replay: `docs/unity-capture-token-bridge-smoke-20261216.json`
- Dry run: `python Tools/compare_pc_ai_context_cases.py --dry-run`
- Model run: `python Tools/compare_pc_ai_context_cases.py --output docs/pc-ai-context-cases-dev-v1.json` (the output path must not already exist)
- Full Python suite after this work: 511 tests passed.

## Limits and next work

The fixture does not separate detail data from “all observations,” all scenes are synthetic, and there was one model run per condition. Current AI output should not be used directly as an instruction: keep structured evidence validation, expert approval, and the grounded rule fallback. Next evaluation should add repeated runs only after fixing the task/action schema and defining adjudicated action labels. Unity live Editor/Quest, fresh real-audio ASR, and two-device communication remain unverified.
