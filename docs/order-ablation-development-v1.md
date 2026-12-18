# Operation history ablation: development pilot

## Question

Can a Scene Token that retains only the first and last operation targets and the maximum operation interval answer a question about the second operation? The added `full`, `summary`, and `fetch` profiles use the existing fixed-format projection and decoder in `Tools/placement_study.py`.

## Data and method

Eight synthetic traces form four pairs. Within each pair, the summary fields are identical while the second operation target differs. The six answer fields are stored separately in `docs/fixtures/order-ablation-development-v1/answers.json`. The experiment executes a deterministic projection/decoder and measures serialized bytes and local processing time over 30 repetitions per case and profile. It makes no model calls.

This is a newly added, post-hoc development pilot designed after reviewing the current information-selection hypothesis. It is **not blind**, is not an independent real-world generalization evaluation, and does not measure natural language understanding, network latency, sensor error, or human support quality. The labels are independent of the tested projection code, but the traces are deliberately constructed counterexamples.

## Results

Eight cases × six fixed questions = 48 answers. Byte totals cover all eight cases; time is the local projection, serialization, and decode path.

| Profile | Correct | Missing | Wrong | Total bytes | Mean bytes/case | Median time | p95 time |
|---|---:|---:|---:|---:|---:|---:|---:|
| Full history | 48/48 | 0 | 0 | 2,260 B | 282.5 B | 18.0 µs | 18.5 µs |
| First + last + max interval | 40/48 | 8 | 0 | 1,964 B | 245.5 B | 16.9 µs | 17.4 µs |
| Summary + fetch second operation | 48/48 | 0 | 0 | 2,564 B | 320.5 B | 28.0 µs | 29.1 µs |

All eight missing answers under the summary profile were the second-operation target. The summary used 13.1% fewer bytes than full history in this synthetic set, but could not answer that omitted-history question. Fetch restored the answers; its measured payload was 13.5% larger than full history because the request and reply were counted, and median local processing time was 11.1 µs higher than summary. These timings do not include transport or remote reconstruction.

## Interpretation

The result supports a narrow design claim: a summary that removes intermediate operation targets cannot answer queries that depend on those targets. It does not establish that the same summary is adequate for other task families. An adaptive design should either retain the history required by the intended query set or explicitly retrieve omitted events and account for the added bytes and delay.

## Reproduction and artifacts

```powershell
python -X utf8 -B Tools/research_runner.py --local-task order-history-ablation-development-pilot
python -X utf8 -B -m unittest Tools.tests.test_research_runner Tools.tests.test_placement_study
```

Machine-readable run: `SceneTokenLogs/order-ablation-20261216-150132-864657/report.json`. Runner execution record: `SceneTokenLogs/local-task-20261216-150132-872575/final-report.json`.
