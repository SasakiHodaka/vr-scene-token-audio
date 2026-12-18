# PC development milestone — 2026-12-18

## Progress

```text
87.4% reported before the long run
90.1% current provisional area average  ████████████████████████████████████░░░░  PC target 92.6%
```

| Area | Estimate |
|---|---:|
| Scene Token | 99.5% |
| Communication and realtime | 98% |
| Learner VR | 76.5% |
| Expert support | 89.0% |
| AI, audio, learning | 88.5% |
| Equal-weight average | **90.3%** |

The prior saved area estimate was 88.3%. The 90.3% figure is an implementation-based estimate, not a measured study result. The remaining PC target gap is 2.3 points. The visible subset of the master list has 51 complete and 3 open items (54 displayed); the full master contains 221 items.

## Implemented

- Unity learner support carries position, optional rotation, part-origin target, coordinate frame, and evidence through the bridge DTO. The view draws the observed part, socket, and desired part origin separately; the movement arrow points to the desired origin and the label includes distance, signed XYZ offset, and frame.
- Support validation rejects zero, oversized, non-finite, foreign-clock, and expired guidance. Rotation can be omitted while translation-only guidance remains valid.
- Expert issue rows expose a selection action for fresh, observed failures. Selection is tied to the event ID and retained rank, workflow impact, and priority reason. The selected evidence follows the AI candidate, approved support, support record, integrated Token, and later history lookup.
- Issue choices and support decisions expire at the 10-second evidence freshness window. The expert UI disables stale actions; the API rejects stale selections and approvals. A generation counter prevents an older in-flight inference from replacing a candidate for the newly selected issue.
- A Session restore still rejects malformed replacement snapshots before clearing the active view.

## Observed examples

In the two-problem `priority-browser` PC fixture, the expert page displayed:

```text
rank 1: upper-board -> leg-socket | prerequisite_blocked | workflow_prerequisite_gap
rank 2: magnetic-leg -> board-slot | active_phase | active_work_phase
```

Selecting rank 1 produced the grounded instruction that `magnetic-leg` is the current phase and `upper-board` should wait until the phase and part are confirmed. The support plan intentionally contained no unsupported upper-board position guide. The selected issue event ID was kept in the approved evidence and recorded with its priority basis.

Fresh issue selection and approval were exercised in the browser. After the 10-second window, the same expert UI showed both issues as aging and disabled selection, approval, rejection, edit, and direct support.

Actual local Ollama `qwen3:4b` integration ran the synthetic drone and panel-kit scenarios through candidate, expert approval, learner delivery, and `attached_after_approval`: [saved JSON artifact](ollama-pc-e2e-smoke-20261218-final-unity-delivery.json). Both selected `check_socket` and delivered `guide` support. These are synthetic PC workbench runs, not observed physical work.

## Verification

- Python suite: **607/607 passed** in 66.204 seconds.
- Unity receiver stub harness: **5/5 passed**.
- Production receiver, bridge, and support view compiled against installed Unity 6000.0.58f2 managed assemblies. `SceneObservationRecorder` was stubbed.
- The actual drone and panel-kit learner-delivery JSON objects parsed through the C# DTO and passed after bridge envelope normalization: **2/2**.
- `git diff --check` passed, with existing LF/CRLF working-copy notices.

Unity Editor MCP had zero connected Editors. Automatic command review rejected launching the batch Editor, so no alternate Editor launch was attempted. Unity JsonUtility/EditMode/PlayMode, Quest, two-device networking, real microphone/ASR, and physical support outcomes remain unverified. The Unity compile and DTO runner prove only static C# compatibility and managed DTO contract behavior.

Approximate elapsed work time at the 90% checkpoint was **185 minutes**, inferred from UTC turn timestamps. Subsequent continuation below added expert workflow-readiness presentation, receiver recovery, and repeated fault injection; the PC target remains 92.6%.

## Expert workflow-readiness continuation

- The expert-only state route now carries the AssemblyDefinition-derived workflow readiness separately from the common Scene Token view.
- The browser shows currently executable DAG steps, required tools that are unobserved or observed unavailable, evidence IDs, and prerequisite-blocked steps as distinct statuses. It does not treat an unknown future tool state as an observation.
- The synthetic browser fixture covers three simultaneous states: `install-leg` held for unobserved `hex-driver`, `secure-pin` executable, and `install-board` waiting for `install-leg`. Screenshot: [expert workflow-readiness view](workflow-readiness-expert-view-20261218.png).
- The independent receiver now restarts once after process exit or response timeout and replays the validated complete Token; focused fault-injection tests cover both conditions without a ResourceWarning.
- Full Python suite after these changes: **611/611 passed**. Browser interaction used the synthetic PC fixture; no physical tool sensing was involved.
- Repeated the actual local Ollama `qwen3:4b` loop after receiver recovery changes: both drone and panel-kit selected `check_socket`, delivered position/rotation guidance after approval, and recorded `attached_after_approval`. [JSON artifact](ollama-pc-e2e-smoke-20261218-final-receiver-recovery.json). Candidate text is deterministic grounded guidance; the model selected the action.
- Added `Tools/pc_receiver_recovery_smoke.py` and ran 60 consecutive synthetic Token updates with six receiver process exits and one injected timeout. All seven recovered, sequence gaps were zero, and local send/restore latency was 30.9 ms median / 131.8 ms p95 / 159.6 ms max. [Raw run record](receiver-recovery-smoke-20261218.json).
- Observed candidate text for the drone: 「magnetic-legをsimulated_workbench座標でX+0.025 m、軸(+0.000, -1.000, +0.000)まわりに+90.0°調整し、leg-socketの取付基準点を合わせてください。」 The panel-kit candidate named `base-rail` and `rail-slot` with the same measured correction. The delivered pose carried `translation_delta_m=[0.025,0,0]`, rotation axis `[0,-1,0]`, angle `90.0°`, coordinate frame `simulated_workbench`, and assembly-definition version. These are synthetic workbench observations, not physical measurements.
- Expert-support estimate is 89.0%; AI/support processing is 88.5% after receiver recovery stress validation. The equal-weight average is now **90.3% provisional**, with **2.3 points** to the PC goal. The visible master subset remains **51 complete / 3 open**; it is not the 221-item whole.
- The continuation after the original 90% checkpoint took approximately **35 minutes**, bringing total focused work to roughly **220 minutes** by UTC timestamps.
