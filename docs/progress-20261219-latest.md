# Development status (2026-12-19)

![Progress overview](progress-20261219-latest.svg)

[Open the SVG progress visualization](progress-20261219-latest.svg).

## Progress snapshot

| Area | Reported progress | Verification boundary |
|---|---:|---|
| Scene Token structure | 98% | PC contract / tests; device integration remains |
| Communication and real-time behavior | 95% | loopback synthetic transport; remote network remains |
| Beginner VR environment | 66% | browser/PC evidence; Unity and Quest remain |
| Expert support environment | 81% | browser/PC evidence; Unity and Quest remain |
| AI, voice, and learning | 79% | local synthetic PC integration; research evaluation remains |
| Overall | **90.5%** | provisional project estimate |
| Pre-device target | **92.6%** | 2.1 points remaining |

These are carried-forward project estimates, not percentages derived from this session. This session did not raise them.

## Current verified results

- Python tests: **632/632 passed** in **68.878 s**.
- C# standalone compile against Unity managed assemblies passed; support DTO checks 2/2 and receiver stub tests 5/5. No Unity Editor/PlayMode/Quest execution occurred.
- Real local Ollama PC smoke: drone and panel-kit both completed approval, guide delivery, and attached_after_approval using synthetic scenarios.
- Missing target IDs are represented as null. If every target ID is missing, target-order inference abstains with insufficient-information.

## Data and transport

The saved replay contains 23 rows and 3 operations; the operation target IDs are all unavailable. Source acquisition time and source work-definition references are absent. Do not present this replay as participant data or a measured physical session. Details are in [the manifest](purpose-context-selection-smoke-20261219-data-v6.json).

For a 3,041-byte selected fragment, the local fixture delivered 100 requests over 100 fresh HTTPS connections in 591,700 TCP-stream bytes and over one reused HTTPS connection in 357,179 bytes (39.6% fewer). HTTP controls were 345,000 and 346,000 bytes. The recorded per-request stream field is explicitly named `tcp_stream_payload_bytes_per_request`. This is loopback-only evidence; it excludes IP/TCP/link headers, retransmissions, Wi-Fi, remote routing, and Quest. See [raw measurements](loopback-tls-transport-20261219-r100-reuse-final-v3.json).

## Register counts

The audit keeps the 221-item development parent count, 191-item research checklist, and 224-row evidence ledger separate. The 221 parent items are not all individually enumerated; see [register reconciliation](master-register-reconciliation-20261219.md) and [audit JSON](master-register-audit-20261219.json).

## Remaining checks

1. Unity arbitrary-axis/coordinate-frame execution.
2. Remote or LAN network-path overhead.
3. Unity JsonUtility, EditMode/PlayMode, and Quest runtime validation.

Unity Editor access is blocked by the current entitlement. Final research evaluation, large-scale comparisons, and paper writing remain on hold.
