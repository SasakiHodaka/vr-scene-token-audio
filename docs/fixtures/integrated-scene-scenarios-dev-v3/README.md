# Integrated Scene Token scenario matrix v3

Twelve author-created synthetic development cases, with inputs and answer annotations in separate files. `Tools/integrated_scenario_matrix.py` receives the selected A–F input and the same query/task context. It never receives the answer file; gold is loaded only by the evaluator after predictions.

Cases:

1. Normal part pose restoration (base)
2. Wrong part selection (base)
3. Attachment position error and suggested target position (situation-dependent)
4. Attachment orientation error and suggested target yaw (situation-dependent)
5. Operation order mismatch (history)
6. Repeated failure count (history)
7. Stall duration (history + observation clock)
8. Deictic speech with one held-part candidate (situation-dependent)
9. Speech attention target differing from operation target (situation-dependent)
10. Two unresolved speech candidates; all conditions, including F, must abstain
11. Past operation query (scoped detail retrieval)
12. Approved support followed by observed successful attachment (base + situation)

`answers.json` predeclares the minimum information condition for answerable cases. B/C/D/E/F/A use the same query. Case S10 is fundamentally ambiguous even with all fixture data. A is called `A_legacy_projection`: it is a compact legacy-shaped semantic projection, not a production `pc-support/1` serializer. `normalized_content_bytes` compares the information values after removing the format envelope; wire bytes include each condition's actual serialized envelope. Query/task context is shared and excluded from all byte counts.

## Development run 1 summary

| Condition | Correct answers / answerable | Appropriate abstentions (information-limited + fundamental) | Inappropriate abstentions | Unsupported assertions | Detail requests | Total JSON bytes | Normalized content bytes | Median rule time |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A legacy projection | 11/11 | 0 + 1 | 0 | 0 | 0 | 3,385 | 2,557 | 0.0014 ms |
| B base | 2/2 | 9 + 1 | 0 | 0 | 0 | 17,566 | 1,166 | 0.0005 ms |
| C base + history | 5/5 | 6 + 1 | 0 | 0 | 0 | 17,956 | 1,457 | 0.0006 ms |
| D through situation | 10/10 | 1 + 1 | 0 | 0 | 0 | 18,642 | 2,174 | 0.0014 ms |
| E on-demand detail | 11/11 | 0 + 1 | 0 | 0 | 1 | 19,420 | 2,284 | 0.0014 ms |
| F all observations | 11/11 | 0 + 1 | 0 | 0 | 0 | 19,109 | 2,557 | 0.0014 ms |

The `correct` policy count is 12/12 for all conditions because safe abstention is correct when the condition lacks a declared required layer or when the case is fundamentally ambiguous. It must not be read as 12/12 support answers. Answer coverage is shown separately above. The structured rule evaluator is intentionally limited to these declared fields, so these results confirm fixture/scoring behavior, not generalization or human/AI support efficacy.

E requests only the event type `operation`, part `gear-C`, sequence at or before 7, and six named fields. The sender archive returns the single matching event S11/e6; event S11/e8 is not sent. E's total includes initial token + request + response. F sends the full fixture observations once. In this matrix E costs 19,420 B aggregate versus F's 19,109 B, although it requests detail in only one case.

`results/run-1.json` is the saved A–F comparison. `results/run-1.json` also contains a real serialized D token example and the actual E request/response. Processing times are in-process structured rule evaluation only (30 repetitions per case); they exclude schema validation, JSON parsing, HTTP/process I/O, and network latency. p95/max fields are over the twelve per-case medians, not raw execution samples.

Run from the repository root:

```powershell
python -X utf8 -B Tools/integrated_scenario_matrix.py --directory docs/fixtures/integrated-scene-scenarios-dev-v3 --result docs/fixtures/integrated-scene-scenarios-dev-v3/results/run-next.json
```
