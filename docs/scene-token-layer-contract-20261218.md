# Scene Token four-layer contract

This document records the implemented PC contract in `scene_token_integrated.py`, `scene_token_integrated_delta.py`, `scene_token_detail_protocol.py`, the JSON schema, and the Unity receiver projection. It describes behavior that tests can verify; device timing, bandwidth and user benefit remain unmeasured.

## Shared envelope

All senders adapt to `scene-token-integrated/1`. The identity carries a stable token ID derived from source schema, source ID, session ID and source sequence; it also carries session/clock/frame, observation time, source schema and source ID. The four layer names are invariant across source adapters. Fields use tagged states: `observed`, `not_acquired`, `not_applicable`, `unknown`, or `retrieval_failed`. Only `observed` may carry a non-null value. A missing value is never silently converted to an empty observation.

## Layer lifecycle

| Layer | Information and purpose | Acquisition and update | Transmission and retention | Missing or stale handling |
|---|---|---|---|---|
| `base` | Current scene state, physical attachments/pose, process state and catalog/definition reference | Snapshot from `pc-support/1` or validated collaboration frame. Rebuilt for each source version/sequence. Keep only current points/processes/time/gap/withheld; source rolling events are excluded. | Sent as the minimum receiver state in snapshots and layer deltas. A checkpoint may retain a current-state copy. | Absent source field is `not_acquired`; explicit null is `unknown`; history gap remains visible. Physical attachment and derived DAG progress are separate named values. |
| `history_summary` | Operation order and scope, counts, latest event, bounded checkpoint tail | Derived from the source F2 summary or frame events. Scope travels with the order. Counts are useful as complete totals only when source coverage says complete. Updated with each source sequence or checkpoint. | Compact summary stays in the common token; checkpoint tail is bounded (`tail_limit`, default 256). The source event archive remains the authority for older detail. | Missing summary is `not_acquired`; incomplete coverage is not a total. Required detail is fetched or the consumer holds its judgment. |
| `situation_dependent` | Failures, stalls, speech, support state, relations and versioned forecast candidates relevant to current interpretation | Projected from current source context/events and AssemblyDefinition. Refresh when source sequence changes. Forecasts remain explicitly non-observed and do not rewrite physical state. | Delivered in snapshots/deltas when changed; available to expert/AI interpretation. Forecast evidence IDs are also listed in `on_demand_detail.evidence_refs`. | Missing and unknown tags are preserved. Sequence-mismatched forecasts become `unknown`; missing forecast input is `not_acquired`. Conflicting issues retain separate evidence and are ranked only when a matching versioned workflow is available. |
| `on_demand_detail` | Event/evidence/reference roots needed to inspect or replay a specific claim | Initially may be `not_acquired`. Receiver requests only supported fields, bound to session/token/sequence with a hashed request ID and optional event filters. Sender responds from the archive with explicit coverage. | Detail response is attached only to the matching token; source archive is retained separately. No broad event duplication is required in the common snapshot. | Reject mismatched or malformed response. Incomplete coverage, timeout or missing roots remain unavailable; downstream support abstains or requests more information. |

## Transport, updates and recovery

The envelope declares `snapshot`, `source_update`, `delta`, or `checkpoint`. A delta carries its base token ID and a strictly advancing sequence; application rejects cross-session, stale, or wrong-base packets. Receivers can use a checkpoint to restore current state and a bounded tail, then fetch older details from the source archive. The source sequence is not replaced by the checkpoint's applied sequence.

The optional `situation_dependent.forecast` tagged field is backward-compatible with integrated/1 receivers that do not provide it. New adapters carry behavioral operation-history forecasts separately from definition-derived work candidates. The wrapper marks `is_observed_fact: false`; behavioral forecasts require a matching source sequence, while conditional workflow candidates carry preconditions, evidence, and invalidation conditions. Receivers preserve the tagged result without treating it as observed state.

The implementation has PC regressions for source adapters, all four layer validations, tagged status rules, snapshot restoration, delta round-trip/stale and cross-session rejection, checkpoint tail validation, detail request integrity and coverage, and Unity JSON projection. This is structural and deterministic PC verification, not proof of real transport loss behavior or device retention limits.

## Recipient and prediction boundary

Beginner, expert, AI and observer requests share one fragment contract; recipient/purpose changes default precision and evidence burden, while explicit requests override defaults. This is a selection policy, not four different Scene Token schemas. AssemblyDefinition-derived future candidates include required parts/tools, evidence and token version/sequence/time, and are explicitly neither observed facts nor behavioral predictions. A token update invalidates the candidates for recomputation. See `purpose-selection-and-tool-readiness-20261218.md` and `tool-forecast-example-20261218.json`.

`base.processes.value.active_work_requirements` carries the current workflow requirement projection alongside observed process states and derived assembly progress. Its status is tagged independently (`ready`, blocked/unknown variants, or `not_acquired`), and the projection includes the AssemblyDefinition ID/version, phase, part, mount, required tools and evidence IDs. `is_observed_fact: false` marks definition-derived values. This common field exists for both adapters: `pc-support/1` derives it from the current progress/evidence, while collaboration frames without that source remain explicitly `not_acquired`. Independent restoration exposes it as `work_requirements`; it never changes the physical attachment facts in `base.state`.

## Verification references

- `Tools/tests/test_scene_token_integrated.py`
- `Tools/tests/test_pc_support_loop.py` (detail retrieval, stale handling and insufficient-history abstention)
- `Tools/tests/test_pc_receiver.py`
- Full Python suite on 2026-12-18 after the current code changes: **618/618 passed** (including integrated-token and receiver regressions).

Unity Editor/Quest compilation, actual transport behavior, and physical device storage remain unverified.


### Forecast freshness rule

A behavioral forecast whose `as_of_sequence` differs from the current token sequence is not current guidance. The adapter emits `unknown` for a stale non-empty prediction. A stale empty `insufficient_history` result may preserve only its abstention reason and source/current sequence metadata; it does not carry stale predictions. Definition-derived conditional work candidates remain separately tagged and are not observations or behavioral predictions.

Definition-derived work projections carry an `as_of` tuple (Token version, sequence, observation time) and a `freshness` policy. They expire on version or sequence change and must be recomputed after relevant process-state change, definition identity change, or an observation gap. The expert browser checks both version and sequence before displaying either behavioral or definition-derived candidates. A stale sidecar forecast cannot bypass the shared-layer check.
