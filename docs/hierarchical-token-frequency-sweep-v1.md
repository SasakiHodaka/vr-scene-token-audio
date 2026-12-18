# Scene Token information layout frequency sweep

## Question and conditions

This local development simulation compares four layouts over the eight post-hoc synthetic cases in `order-ablation-development-v1`:

- **A Full:** send full operation history for every query.
- **B Summary:** send first/last operation target and maximum interval; never retrieve omitted history.
- **C On-demand:** send summary, then request and receive the second operation for a history query.
- **D Query-adaptive:** choose full history for a declared history query and summary for a basic query before encoding.

The workload has 100 requests for each detail-query frequency from 0% to 100% in 10-point steps. `last` is the summary-answerable query and `second` requires omitted history. The same eight development cases are cycled to construct each workload. The common user-query bytes are counted for every method. C also counts both the extra retrieval request and response. Logical round trips are modeled; no network connection is used.

This is **not** an independent or blind evaluation. The cases were deliberately authored after examining the information-selection claim, then reused from the prior development pilot. The frequency values are experimental controls, not estimates of real work-query prevalence. D assumes the query purpose is known and correctly declared before Scene Token composition; it does not test an automatic purpose classifier or selection based on ambient work scene.

## Accuracy and total bytes per 100 requests

| Detail-query rate | A accuracy / bytes | B accuracy / bytes | C accuracy / bytes | D accuracy / bytes |
|---:|---:|---:|---:|---:|
| 0% | 100% / 31,334 B | 100% / 27,634 B | 100% / 27,634 B | 100% / 27,634 B |
| 10% | 100% / 31,354 B | 90% / 27,654 B | 100% / 28,426 B | 100% / 28,024 B |
| 20% | 100% / 31,374 B | 80% / 27,674 B | 100% / 29,226 B | 100% / 28,414 B |
| 30% | 100% / 31,394 B | 70% / 27,694 B | 100% / 30,030 B | 100% / 28,804 B |
| 40% | 100% / 31,414 B | 60% / 27,714 B | 100% / 30,834 B | 100% / 29,194 B |
| 50% | 100% / 31,434 B | 50% / 27,734 B | 100% / 31,626 B | 100% / 29,584 B |
| 60% | 100% / 31,454 B | 40% / 27,754 B | 100% / 32,426 B | 100% / 29,974 B |
| 70% | 100% / 31,474 B | 30% / 27,774 B | 100% / 33,230 B | 100% / 30,364 B |
| 80% | 100% / 31,494 B | 20% / 27,794 B | 100% / 34,034 B | 100% / 30,754 B |
| 90% | 100% / 31,514 B | 10% / 27,814 B | 100% / 34,826 B | 100% / 31,144 B |
| 100% | 100% / 31,534 B | 0% / 27,834 B | 100% / 35,626 B | 100% / 31,534 B |

At 50% history queries, D used 29,584 B versus A's 31,434 B and C's 31,626 B, with 100/100 answers in this idealized run. D sent full history for 50 requests and summary for 50. C made 50 detail requests and modeled 50 extra round trips; D made no extra retrievals. At 100%, D converged to A's bytes, while C exceeded A because each detail query added a request and reply.

At the 50% condition, per-request local processing time was:

| Profile | Mean | Median | p95 | Maximum |
|---|---:|---:|---:|---:|
| A Full | 20.216 µs | 19.9 µs | 20.4 µs | 40.7 µs |
| B Summary | 19.241 µs | 19.2 µs | 19.7 µs | 25.3 µs |
| C On-demand | 24.075 µs | 24.05 µs | 30.3 µs | 33.6 µs |
| D Query-adaptive | 19.271 µs | 19.4 µs | 20.2 µs | 22.2 µs |

## Retrieval faults and time

At a 50% detail-query rate, C's ideal successful retrieval condition answered 100/100 questions. When every requested detail was unavailable, it answered 50/100, sent 50 requests, and had no successful retrievals. In the late condition, replies eventually arrived and their bytes were counted, but all missed a modeled one-extra-round-trip deadline; accuracy was 50/100. The delay and round-trip counts are scenario assumptions, not measured network behavior.

Per-request local serialization, projection, and decode timings are included in the JSON report with mean, median, p95, and maximum. They exclude network transmission, real retrieval delay, Unity processing, and any purpose-classification cost. They are microbenchmarks on synthetic inputs and should not be used to claim real-time network performance.

## Narrow finding and next validation

Under the declared-query assumption, sending detailed history only for history-dependent queries preserved accuracy while using fewer bytes than full history when detail-query frequency was below 100%. C preserves answers when retrieval succeeds, but it adds a round trip per detail request and loses answerability on retrieval failure or deadline miss. This indicates a trade-off boundary in the synthetic protocol, not general evidence that D is superior.

Before an independent evaluation, freeze the representation rules, query-purpose source, retrieval deadline, retry policy, and scoring protocol. Then create new work scenes and gold answers without changing D after viewing those answers. The evaluation should also test purpose misclassification and measured two-process/network latency.

## Reproduction

```powershell
python -X utf8 -B Tools/research_runner.py --local-task hierarchical-token-frequency-sweep-development
python -X utf8 -B -m unittest Tools.tests.test_hierarchical_sweep Tools.tests.test_research_runner Tools.tests.test_placement_study
```

Machine-readable report: `SceneTokenLogs/hierarchical-sweep-20261216-150641-820129/report.json`. Runner record: `SceneTokenLogs/local-task-20261216-150641-*/final-report.json`.
