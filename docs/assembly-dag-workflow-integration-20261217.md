# Assembly DAG workflow integration (2026-12-17)

## Implemented

- `scene-token-assembly-definition/1` is the workflow input for the PC trial engine. `Trial` no longer authorizes an operation by indexing the drone `STEPS` tuple.
- The simulator, trial restore path, live forecast target map, Scene Token projection, support diagnosis, expert preview, and Unity support delivery now use the same definition instance for a Session.
- Versioned definitions are serialized to `assembly-definition.json` when a Session is created. Resume loads that persisted definition; supplying a different definition ID/version is rejected.
- `panel-kit@dev-1` is a development fixture with a base rail, two independent panels, and a cross brace requiring both panels. This exercises dependency gating and order-independent completion.
- Detaching a part records only that part's observed physical detachment. Dependent phases are derived as invalid while prerequisites are absent; downstream physical attachments remain unchanged until individually observed to detach. Reattaching the prerequisite can make still-present downstream work logically valid again. `Trial.restore` reconstructs physical state from the observation archive.
- Unity support plans include the Scene Token's assembly definition ID/version even when geometric guidance is held for missing observations.

## PC integration checks

The new `Tools/tests/test_pc_assembly_workflow.py` checks:

1. panel-kit DAG readiness, parallel left/right installation, right-before-left completion, detach/retry, and archive restore;
2. Session persistence of the definition and recovery of its exact ID/version and workflow state;
3. version mismatch rejection;
4. a wrong-slot observation through Scene Token grounding, expert approval, Unity delivery, and the subsequent observed attachment result;
5. serializer round-trip and unknown prerequisite rejection.

A regression removes the base rail after the panel kit is installed. It verifies that only a base-rail `detach` event is written, the panels and brace remain physically attached, their logical completion is marked invalid with missing prerequisites, and replay preserves the same physical state. Reinstalling the base rail revalidates the still-observed downstream attachments without fabricating attach events.

The workflow projection is carried in `pc-support/1.assembly_progress`, then adapted to `scene-token-integrated/1.layers.base.processes.value.derived_assembly_progress`. `observed_states` remains a separate tagged field. The expert receiver and Unity DTO consume this projection without reading the source event archive. The definition ID/version is also present in `layers.base.catalog` and `extensions.assembly_definition_ref`.

Current regression coverage includes invalidation/revalidation, archive replay, definition mismatch abstention, versioned Session resume, receiver-only display, and Unity JSON payload mapping. The full-suite result is recorded in `RESUME.md` after the current run.

The development fixture does not contain observed target poses in the trial stream. The approved support therefore carries the correct target and definition reference but stays at `status=hold` with no numeric spatial guide. This is intentional fail-closed behavior.

## Remaining boundary

- Unity Editor, Quest, and physical two-device behavior remain unverified.
- The default drone definition is a PC simulator fixture. Its simulated coordinates must not be applied to Unity observations; coordinate-frame and definition identity checks continue to hold numeric guidance.
- The pilot assembly scenarios are development fixtures, not evidence that every real assembly task is supported.
- Other workflow consumers should keep receiving the same `AssemblyDefinition` object from Session configuration instead of rebuilding local part/phase maps.
