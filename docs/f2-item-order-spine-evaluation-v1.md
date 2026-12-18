# F2 item-level Scene Token with operation-order spine

## Revision

F previously sent the entire event list in every situation-selected detailed token. The revised F2 keeps a compact ordered list of operation target IDs as a reliability spine, then includes only incident-relevant records and fields:

- Failure/rejection: failure action, reason, target, time, and adjacent operations.
- Stall: the operation targets and timestamps bordering the long interval.
- Phase transition: transition endpoints and neighboring operations.
- Support request: utterance and neighboring operation context.
- All requests: operation target order, allowing ordered-target queries without a follow-up fetch.

The E/F situation decision still uses only observed events. It is made before the query and answer key are loaded. The PC-side composition API now accepts `precision: "target-order"`, returns a compact ordered target sequence, and includes evidence roots for its source operation events. The live preview uses the same composition function. Unity-originated operation events already carry object and target IDs into this composition path.

## Evaluation fixture and results

The v4 fixture was authored after the policy and field layout were frozen. It contains eight synthetic tasks and two queries per task (16 total): current last-operation target and second-operation target. The answer key is separate. This is an internally authored synthetic holdout, not blind, third-party, real-work, or Quest validation.

| F representation | Retrieval condition | Correct | Bytes | Detail fetches | Logical round trips |
|---|---|---:|---:|---:|---:|
| F: full event list on selected situations | Available | 16/16 (100%) | 5,797 B | 4 | 20 |
| F2: order spine + selected event fields | Available | 16/16 (100%) | 5,552 B | 0 | 16 |
| F: full event list on selected situations | Unavailable | 12/16 (75%) | 5,460 B | 4 failed | 20 |
| F2: order spine + selected event fields | Unavailable | 16/16 (100%) | 5,552 B | 0 | 16 |
| F: full event list on selected situations | Late | 12/16 (75%) | 5,797 B | 4 late | 24 |
| F2: order spine + selected event fields | Late | 16/16 (100%) | 5,552 B | 0 | 16 |

On this fixture, F2 retained 100% accuracy and reduced bytes by 245 B (4.2%) relative to F. It removed four detail requests and four logical round trips. Under simulated detail-fetch failure or lateness, F2 scored 100% while F scored 75%. These results apply to the two target-order questions: the order spine itself is sufficient to answer the second-target query. They do not show that F2 can answer arbitrary incident-cause or support questions during retrieval failure.

Local median processing time was 19.0 µs for F and 17.15 µs for F2 in the available condition. This includes Python serialization and decoding only. The comparison does not measure a real transport, request latency, Unity frame cost, or end-to-end deadline.

## What was overselected and what was missing

In the v4 holdout, the situation rule selected incident details for four cases: rejection, a long stall, a phase transition, and a support request. Under F, each detailed case also sent those full records with its basic last-target query. The other four routine cases did not preselect a full history; their second-target questions caused four follow-up requests. F2 avoids both costs for this query set by always retaining the ordered target spine and adding only the selected incident records.

The selected records included, respectively: the rejected part and reason plus adjacent operations; the two stall-boundary operations and times; the phase transition with neighboring operations; and the support utterance with neighboring operations. The answer key and query types did not enter the selector. However, this fixture does not test whether the selected incident fields suffice for questions about root cause, error counts, speech meaning, or prior support outcomes.

## Earlier B accuracy discrepancy

The old 8-case ablation asked six fixed questions per case and scored summary B at 40/48 (83.3%). The frequency sweep's B score was 100% only at 0% detailed queries; at 50% it was 50%. Those are different question distributions. The 12-case situation test also used `last` and `second` on every case and scored B at 50%. These results are consistent once the denominator and query mix are stated.

The earlier 12-case situation fixture and the intermediate v2/v3 fixtures have been reclassified as development data because they informed the F2 changes. The v4 result is the separate synthetic evaluation artifact for the frozen F2 layout; do not use v4 to tune the policy without making a new evaluation set.

On the reclassified 12-case development set, the final F2 revision scored 24/24 in the available, unavailable, and late retrieval conditions for these same two target-order questions. It used 8,800 B vs. F's 9,695 B and needed 0 vs. 3 detail fetches. This result was used during development and is not additional holdout evidence.

## Actual-system integration and limits

The new `target-order` representation is implemented in `scene_token_contract_composition.py` and covered by an encode/receive/compose test through the existing Unity observation pipeline. It was also sent through the existing `scene_token_live_preview.py` `/composition/request` endpoint using a separate local server process and HTTP client process. The PC receiver returned the `target-sequence` fragment with ordered target IDs and evidence roots. The recorded transfer was 118 B request + 1,561 B response in one HTTP round trip.

The first response took about 545 ms from the client, including cold server/source initialization and composition. This is not raw network latency. The source used a synthetic PC fixture, not a running Unity capture. No two-device transfer, Unity runtime display, or Quest operation was tested.

## Reproduction and artifacts

```powershell
python -X utf8 -B Tools/research_runner.py --local-task f2-item-order-spine-final-holdout
python -X utf8 -B Tools/research_runner.py --local-task f2-local-http-composition-probe
python -X utf8 -B Tools/tests/test_scene_token_contract_composition.py
python -X utf8 -B Tools/tests/test_unity_observation_pipeline.py
```

Fixture: `docs/fixtures/situation-adaptation-holdout-v4/`. Machine-readable evaluation: `SceneTokenLogs/f2-final-holdout-20261216-153142-241136/report.json`. Reclassified development run: `SceneTokenLogs/situation-adaptation-20261216-153707-889144/report.json`. Local HTTP probe: `SceneTokenLogs/f2-http-probe-20261216-153623-585047/report.json`. The evaluation report records hashes of the case file, answer key, policy, and experiment code.

## 2026-12-19 target-identity qualification

The saved Unity replay fixture contains blank target IDs for its grab/release/attach events. The compact target sequence is lossless only when target IDs are observed; blank IDs are normalized to null, and an all-missing target set now yields insufficient information. This correction is in Tools/scene_token_contract_composition.py; see the regression test and [corrected replay](purpose-context-selection-smoke-20261219-null-targets-held.json). Earlier results on fixtures with explicit target IDs remain scoped to those fixtures and do not establish target-order coverage for this replay.
