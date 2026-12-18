# Scene Token transport follow-up (2026-12-16)

## Finding: why the 37.1% token reduction did not affect PC traffic

The 26,902 B Unity collaboration token duplicated evidence in both
`layers.on_demand_detail.evidence` and
`extensions.source_metadata.evidence`. The canonical evidence body was already
available in the detail layer. The collaboration adapter now keeps that body
once and records `evidence_location` in source metadata. A same-token byte
comparison retained the 10,058 B detail evidence and reduced the token to
16,917 B (9,985 B / 37.1% less).

That duplication was not present in the PC benchmark path: it creates
`pc-support/1` tokens via `from_pc_support`, whose extensions did not carry the
duplicated evidence. Therefore the Unity adapter optimization could not change
the prior 8,619,703 B PC benchmark total.

## Wire response optimization

Inspection of `Session.route` showed that integrated-token routes returned the
entire restored view, interpretation, support candidate, and detail exchange
to the sender. The browser refreshes its display from `/state`, so this repeated
response was unnecessary for the sender. Internal live sends now request
`Prefer: return=minimal`; the HTTP handler still validates and applies the
token, then returns an acknowledgement with session/token/sequence/mode. Normal
requests without that preference retain the full response contract.

For the same synthetic 1,000-pose-update localhost benchmark:

| Measure | Before | After |
|---|---:|---:|
| Request + response body bytes | 8,619,703 B | 3,051,247 B |
| Reduction | — | 5,568,456 B (64.6%) |
| Request bytes after | — | 2,828,506 B |
| Response bytes after | — | 222,741 B |
| HTTP exchanges | 1,002 | 1,002 |
| Snapshot / Delta / Checkpoint count | 1 / 998 / 3 | 1 / 998 / 3 |
| Send-to-receiver median | 60.840 ms | 61.042 ms |
| Send-to-receiver p95 | 93.564 ms | 93.496 ms |

State was applied through the same independent receiver process. The post-run
state hash was recorded in the JSON result. Hashes differ between runs because
sessions use generated identifiers; the benchmark does not claim byte-identical
session payloads. Timing did not materially improve; the measured gain is in
wire body volume.

Current ACK example:

```json
{"schema":"scene-token-ack/1","session_id":"…","token_id":"…","sequence":1007,"transport_mode":"delta","accepted":true}
```

## Runtime findings and remaining work

After the wire change, capture/projection remains the dominant local processing
cost: median 32.358 ms total, including 14.920 ms token projection and 3.177 ms
F2 composition. Sender HTTP round trip was 23.541 ms median; receiver process
was 3.234 ms median. The projection currently calls `study.produce(rows, {})`,
then projects and scans the complete `rows` sequence. It is not incremental.
An incremental state cache was not added because it must preserve gap handling,
event ordering, history, rejection expiry, speech context, and checkpoint
recovery; an unverified partial cache could silently alter support decisions.
The 10,000-update integrated run and incremental/full-replay equivalence test
remain outstanding.

Unity runtime, Quest, two-device network, and real microphone/ASR were not
verified in this run. No Unity license or PowerShell execution-policy workaround
was made.

## Artifacts

- `docs/integrated-http-1000-update-optimized-20261216.json` — pre-ACK baseline.
- `docs/integrated-http-1000-update-compact-ack-final-20261216.json` — updated
  1,000-update measurement, including request and response bytes separately.
- `Tools/benchmark_integrated_http_updates.py` — benchmark aggregation.
- `Tools/pc_support_loop.py` — HTTP acknowledgement handling and timing logs.
- `Tools/scene_token_integrated.py` — evidence deduplication in the Unity
  collaboration adapter.

The full Python suite passed 515 tests after the transport change. The benchmark
is synthetic workbench traffic over localhost, not measured Unity runtime or
remote network performance.
