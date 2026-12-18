# Situation-based Scene Token selection: first holdout simulation

## Frozen selection rule

Before creating the holdout fixture, `Tools/situation_token_policy.py` was defined to inspect only observed event records. It selects full event history when it sees a failure/rejection, an operation gap of at least 12 seconds, a phase transition, a support request or support-related speech, or an immediately repeated operation target. Otherwise it selects the summary (first/last target and maximum operation interval). The policy API accepts observations only; it cannot receive a question, gold answer, or outcome label.

The holdout fixture was authored after that rule was fixed, and its answer key is stored separately. This is a separate synthetic set from the earlier eight development cases, but it was authored in the same project and is **not third-party, blind, or real-world evidence**.

## Compared methods and workload

Twelve synthetic scenarios each receive the same two queries: the last operation target (answerable from the summary) and the second operation target (requires intermediate history). That gives 24 scored requests, with a 50% detail-query rate.

- **A:** full observed event history on every request.
- **B:** compact summary only.
- **C:** summary, then request the second operation whenever the query needs it.
- **D:** ideal reference that knows the query field before choosing summary or full history.
- **E:** choose summary or full history from observed work events before any query.
- **F:** E plus retrieval when the receiver lacks the requested second operation.

Every method includes the common query and base token in byte counts. C and F count both the detail request and returned event. One base round trip is modeled per query; retrieval adds a logical round trip. No network was used.

## Successful retrieval condition

| Method | Correct | Accuracy | Total bytes | Detail retrieval requests | Logical round trips | Median local time |
|---|---:|---:|---:|---:|---:|---:|
| A Full | 24/24 | 100% | 10,800 B | 0 | 24 | 19.55 µs |
| B Summary | 12/24 | 50% | 3,946 B | 0 | 24 | 12.8 µs |
| C On-demand | 24/24 | 100% | 5,472 B | 12 | 36 | 20.45 µs |
| D Query-known | 24/24 | 100% | 7,373 B | 0 | 24 | 16.35 µs |
| E Situation | 21/24 | 87.5% | 9,314 B | 0 | 24 | 18.75 µs |
| F Situation + fetch | 24/24 | 100% | 9,695 B | 3 | 27 | 19.05 µs |

The rule preselected full history for 9 of 12 detail queries (75% detail selection recall). It also sent full history for 9 of 12 basic queries (75% basic-query over-selection). E missed three second-operation answers. F recovered those three with three successful retrievals. In this fixture, F was more reliable than E but used more bytes than C because its situation rule sent full history for all queries in nine scenarios.

## Retrieval fault injection

At this workload's 50% detail-query rate:

| Retrieval condition | C On-demand | F Situation + fetch |
|---|---:|---:|
| Available | 24/24 (100%); 12/12 fetches | 24/24 (100%); 3/3 fetches |
| Unavailable | 12/24 (50%); 0 successful fetches | 21/24 (87.5%); 0 successful fetches |
| Late | 12/24 (50%); 12 requests miss deadline | 21/24 (87.5%); 3 requests miss deadline |

Late responses are modeled as arriving after the deadline; their eventual response bytes are counted. Extra round-trip counts represent the scenario model, not measured latency. The advantage under retrieval faults comes from E's preselected history in nine cases; F cannot recover the three low-risk cases when retrieval fails.

## Clarifying the earlier B result

The percentages came from different query sets and denominators, not a change in B:

- The original eight-case ablation asked six fixed questions per case (48 total), including the second-operation question in every case. B answered 40/48 (83.3%); eight second-operation answers were missing.
- In the frequency sweep, the 0% condition asked only summary-answerable `last` queries, so B scored 100% there. At 50% detail queries, B scored 50%, and its accuracy fell as detail-query frequency increased.
- This holdout uses one `last` and one `second` query per case, so B scored 12/24 (50%).

Thus, “B was 100%” describes only the zero-detail-query condition in the frequency sweep, not the fixed-question ablation or this holdout.

## Interpretation and limits

This simulation removes the query-known assumption from E/F and shows a trade-off: situation rules can pre-retain history for some cases and reduce dependence on successful retrieval, but missed situations still require retrieval, while conservative rules over-send history. Here F needed three retrievals rather than C's twelve and withstood simulated retrieval loss better, but its successful-case payload was 77.2% larger than C's (9,695 B vs. 5,472 B). These findings apply only to the authored synthetic traces and the specified rule.

Timing is local serialization, projection, decoding, and retrieval-message construction. It excludes network delay, real retrieval failure probability, Unity processing, and deployed classifier cost. No actual two-device communication or independent third-party labeling was performed. The “holdout” is separate from the earlier eight fixtures and was created after freezing the rule, but it is still an internally authored synthetic evaluation set.

## Reproduction

```powershell
python -X utf8 -B Tools/research_runner.py --local-task situation-based-token-adaptation-holdout
python -X utf8 -B -m unittest Tools.tests.test_situation_token_policy Tools.tests.test_hierarchical_sweep Tools.tests.test_research_runner Tools.tests.test_placement_study
```

Machine-readable run: `SceneTokenLogs/situation-adaptation-20261216-151505-069794/report.json`. Runner record: `SceneTokenLogs/local-task-20261216-151505-*/final-report.json`.

> **Subsequent use:** This fixture was later reused while refining F into an item-level representation and operation-order spine. It is now development data for those revisions. The run above remains the historical result for the earlier F version; it must not be cited as an untouched holdout for F2.
