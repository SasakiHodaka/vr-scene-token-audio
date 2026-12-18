# Runtime interpreter integration — 2026-12-16

> This is the first integration-run record. For the later full-suite result, scoped completeness rules, delta/checkpoint route, and latest 60-case regressions, see `docs/system-integration-regression-20261216.md`; that follow-up supersedes the numeric runtime and byte counts below.

## Outcome

Implemented a shared, label-blind Scene Token interpretation module used by both the standalone integrated-token receiver and the structured regression adapter. The 60 existing synthetic holdout cases remain a regression set; no new evaluation cases were added. A live localhost PC support turn now exercises scoped detail request → HTTP response → token enrichment → re-interpretation → support candidate → expert approval.

This closes part of the reported gap, but does not establish general runtime accuracy: the structured adapter answers its predeclared question types, while the runtime receiver emits a generic support candidate from the same interpreted facts. Their task interfaces are not identical.

## System flow

```text
PC synthetic learner process
  └─ integrated Scene Token /1
       └─ HTTP /integrated-token
            └─ independent receiver subprocess (stdin/stdout JSONL)
                 ├─ schema validation and four-layer interpretation
                 ├─ derives observed position/target relation, speech target,
                 │  current failure and missing information
                 └─ returns support candidate + evidence + optional detail request
       └─ when detail is required: HTTP /detail-request
            └─ sender-side scoped archive adapter returns only matching events
                 └─ validate correlation and apply response to Token
                      └─ independent receiver re-interprets enriched Token
                           └─ PC support loop / local rule-or-AI worker
                                └─ expert approval → learner hint/result log
```

The child receiver sees only the transmitted integrated Token. The parent retains the source archive to answer explicit scoped requests; this archive is not implicitly read by the child. The parent still validates that the initial integrated Token corresponds to the active capture.

## Shared interpretation code

Important excerpt from `Tools/scene_token_interpreter.py`:

```python
def interpret_scene_token(token):
    validate_integrated(token)
    # Read tagged values from base/history/situation/detail layers.
    # Derive position/yaw deltas only when both current and required values
    # are explicitly present. A delta is not, by itself, proof of failure cause.
    ...
    return {
        "observed": observed,
        "requirements": requirements,
        "derived": derived,
        "fact": fact,
        "missing_information": sorted(set(missing)),
        "detail_request": detail_request,
        "support_candidate": support,
        "support_triggered": support_triggered,
        "approval_required": True,
    }
```

The standalone receiver calls this function directly. The 60-case regression adapter calls the same function before projecting its fixed question type; it reads gold labels only after interpretation. The projection/scoring adapter is not used as a substitute for the live PC support loop.

The runtime only triggers a new support inference on current rejection, speech, or a measured stall event of at least 10 seconds. It can retain the latest rejection as context after later movement without re-issuing a stale suggestion.

## Actual receiver output: H13 position mismatch

Actual generated integrated Token excerpt from the frozen author-created synthetic H13 case:

```json
{
  "schema": "scene-token-integrated/1",
  "identity": {"session_id":"dev-h13","sequence":1,"observed_at_s":16.0},
  "layers": {
    "base": {"state":{"status":"observed","value":{"parts":{"gear-R":{"position_m":[0.304,0.2,0.3]}}}}},
    "situation_dependent": {"relations":{"status":"observed","value":{"target_positions_m":{"gear-R":[0.329,0.2,0.3]},"evidence_ids":["H13/position-rule-13"]}}}
  }
}
```

Output from `scene_token_integrated_receiver.process()` on that Token:

```json
{
  "status":"candidate",
  "part_id":"gear-R",
  "suggested_position_m":[0.329,0.2,0.3],
  "translation_to_target_m":[0.025,0.0,0.0],
  "distance_to_target_m":0.025,
  "cause_status":"unconfirmed",
  "evidence_ids":["H13/position-rule-13"],
  "specificity_level":4
}
```

The 2.5 cm offset is a derived relation from synthetic coordinates. The receiver asks the expert to review the proposed target. It does not assert that the offset caused an attachment failure. Coordinate-frame semantics and the producer contract for `target_positions_m` still need confirmation with Unity observations.

## Live detail retrieval and support result

Synthetic PC event stream: grab `magnetic-leg`, then ask “脚を何回つかんだ？”. Before retrieval, the independent receiver returned `needs_more_information` and asked for confirmation. It then issued a token-bound request scoped to the same part and sequence. The actual request was 442 B; response 422 B; total 864 B. Client-measured localhost HTTP round trip was 22.60 ms in this single run. Server-side archive filtering took 0.10 ms in the recorded run. These are one-process-loopback measurements, not two-device performance.

The response contained only the matching `grab` event (`magnetic-leg`, sequence 7). After applying and re-interpreting it, the receiver produced:

```json
{"status":"candidate","text":"magnetic-legの把持記録は1回です。","evidence_ids":["…/10","…/7"],"specificity_level":2,"claim_type":"observed_count"}
```

The PC support loop rendered “脚の把持記録は1回です。” The approval test accepted this candidate and stored a hint with the same evidence IDs. The stored run artifact includes the actual token, request, response, interpretation, candidate, and approved hint.

Retrieval timeout was also simulated. The result remained a confirmation/abstention (“確認できません”), and no count was asserted. Stale-token rejection and duplicate-response idempotence remain covered by the existing protocol tests.

## 60-case regression results

Structured question projection through the shared interpreter (old holdout, used only as regression):

| Condition | Correct answers / 55 F-answerable | Appropriate information abstentions | Fundamental ambiguity abstentions | Unwarranted assertions |
|---|---:|---:|---:|---:|
| B base | 10/55 | 45 | 5 | 0 |
| C base + history | 25/55 | 30 | 5 | 0 |
| D through situation | 50/55 | 5 | 5 | 0 |
| E on-demand | 55/55 | 0 | 5 | 0 |
| F all observations | 55/55 | 0 | 5 | 0 |

This is not the live receiver score. It is the existing question-projection evaluator running through the common interpretation core.

Direct standalone receiver process over the same 60 cases in five projections (300 inputs):

| Projection | Candidate | Needs more information | Errors |
|---|---:|---:|---:|
| B base | 0/60 | 60/60 | 0 |
| C base + history | 0/60 | 60/60 | 0 |
| D through situation | 10/60 | 50/60 | 0 |
| E before parent detail retrieval | 10/60 | 50/60 | 0 |
| F all observations | 10/60 | 50/60 | 0 |

The 10 candidates are the five position-mismatch and five orientation-mismatch items. They are generated from explicit current/required pose relations. The other five task families still need runtime mapping. E in this direct matrix intentionally has no HTTP archive interaction; the separate PC count demo validates the actual live retrieval path. These candidate counts are not answer accuracy and do not mean the original mismatch has been fully eliminated.

## Test and change status

- `python -X utf8 -m unittest discover -s Tools/tests`: **490 tests passed** (the previous 487-test run had two failures).
- Added three tests: runtime H13 translation grounding, timeout-safe abstention, and interpreter input isolation. Updated the count test to require scoped HTTP retrieval, reject the legacy history route, and approve the evidence-bearing result.
- The prior burst-test failure is resolved: the latest rejection remains contextual fact after trailing movement; stale inference is not re-triggered by that movement.
- Requested-vs-missing count test is resolved according to the current contract: missing count information prompts a scoped detail request; when retrieval succeeds, answer from the returned evidence; on timeout, abstain.
- Regression scripts/results: `evaluate_shared_interpreter_regression.py`, `compare_operational_receiver_v2.py`; run artifacts end in `regression-3.json`.
- End-to-end detail demonstration: `run_integrated_count_support_demo.py`; artifact `detail-support-loop-count-demo-4.json`.
- Hash manifest: `shared-interpreter-regression-4-manifest.json` (records implementation, test, frozen dataset and result hashes). Earlier manifests/results remain historical and are not overwritten.

## Remaining gaps

- The shared semantic extraction is now common, but runtime task generation and structured evaluation projections are not the same interface. The 60-case direct receiver regression shows this clearly.
- Runtime support needs additional generic facts for operation-order questions, repeated failures, target conflicts, historical questions, and support outcome queries. No case-specific ID logic should be introduced.
- The runtime receiver currently does not automatically request every detail field needed by the holdout past-operation questions.
- Failure/timeout behavior has a test, but live reconnect, delayed/out-of-order response, and transport loss across process restart are not exercised end-to-end.
- H13 uses authored synthetic geometry. No Unity Editor run, separate machines, Quest, real speech, or human support evaluation was performed.
- The holdout remains author-created synthetic data; this regression does not improve its independence.
