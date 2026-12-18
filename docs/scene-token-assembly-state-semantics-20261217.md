# Scene Token assembly state semantics (2026-12-17)

This is the current integration contract for versioned assembly workflows. It describes implementation semantics, not a final research evaluation.

## Observation and derivation boundary

Physical attachment is an observation. `attachments[part]` changes only when an attach/detach observation is present. The dependency graph never creates, deletes, or rewrites an attachment observation.

Logical phase completion is a derivation. A phase is complete only when the observed target matches its declared mount (or an accepted alternative) and all prerequisite phases are themselves logically complete. If a prerequisite disappears, downstream physical attachments remain observed, while the downstream phase appears in `invalidated_steps` with `physical_attachment_preserved: true` and its missing prerequisites. Re-establishing the prerequisite can revalidate still-present downstream attachments. This does not establish that a prerequisite removal physically caused the downstream object to move.

## Four-layer mapping

| Layer | Current assembly information | Source / update | Retention and transport | Missing or invalid data |
|---|---|---|---|---|
| `layers.base` | `state` contains current positions, rotations, and attachment observations; `processes` contains separately tagged `observed_states` and `derived_assembly_progress`; `catalog` contains the assembly definition reference | Observation projection plus the session's validated `AssemblyDefinition`; recomputed on each source snapshot | Current state is sent in snapshots/deltas. The immutable definition body stays in the session's `assembly-definition.json`; its ID/version reference travels with the token | Explicit tagged `not_acquired`, `unknown`, or `retrieval_failed`; DAG projection is `unavailable` for history/frame/definition mismatch |
| `layers.history_summary` | Operation order/counts, latest event, checkpoint tail | Incremental F2 history and the latest observed event | Bounded per-part order tail (configured default 256); aggregate counts and completeness are checkpointed | Unknown/incomplete history is not interpreted as zero history |
| `layers.situation_dependent` | Failures, speech context, support decision/status, relations | Event-triggered refresh from observations and support lifecycle | Changes travel as deltas; voice PCM remains on the separate voice route | No evidence means no asserted failure or support fact; missing values remain tagged |
| `layers.on_demand_detail` | Event archive slices, evidence objects/references, other detailed records | Requested by receiver when the summary is insufficient | Retrieved by a bounded detail request from the persisted session archive | Retrieval failure is explicit; it does not silently become an empty result |

## Workflow projection fields

`scene-token-assembly-progress/1` contains:

- `completed_phases`: derived logical completion, sorted for stable serialization;
- `physically_attached_phases`: phases whose part is physically observed at a declared target, whether or not prerequisites are valid;
- `ready_steps`: prerequisite-complete steps whose part is not currently observed as attached;
- `blocked_steps`: steps with missing prerequisites, including any existing observed target;
- `invalidated_steps`: still-attached, correctly mounted parts whose prerequisite chain is incomplete;
- `misattached_steps`: observed attachment targets that do not match the definition;
- `definition_id`, `definition_version`, `frame`, and `derivation`.

This object is computed from the token's attachment observations and a matching `AssemblyDefinition`; it does not replace raw process events. Process event states are retained separately because they report what was observed at the time of the event. A receiver should use the derived progress projection for current DAG readiness and the observed event list for event history.

When `definition_id`/`version` disagree, coordinate frames differ, the observation stream has a gap, or the history is invalid, numeric/DAG conclusions are held unavailable. The receiver does not consult the sender's old `pc-support/1` event history: it reads the four-layer integrated token. Unity gets the same current projection through `pc-receiver-unity/2` DTO fields.

## PC checks

`Tools/tests/test_pc_assembly_workflow.py` exercises parallel ready steps, out-of-order parallel completion, definition version mismatch, physical detach with logical invalidation, restore from the observation archive, logical revalidation after prerequisite reattachment, and the integrated receiver/Unity JSON mappings. Unity Editor and Quest runtime behavior are not covered by these PC tests.
