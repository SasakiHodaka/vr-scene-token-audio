# Project resume (2026-12-19)

Current development view: [progress report](docs/progress-20261219-latest.md) and [progress chart](docs/progress-20261219-latest.svg).

## Verified in the current PC session

- Provisional project progress remains **90.5%**, with **2.1 points** to the stated 92.6% pre-device target. No percentage was increased from static or synthetic evidence.
- Python suite: **632/632 passed** after the final parser and manifest changes (68.878 s).
- Unity-facing receiver/support C# standalone compile passed against installed Unity managed assemblies; support DTO payload validation passed 2/2. Receiver stub harness passed 5/5. These are static/stub checks, not Unity Editor, JsonUtility, PlayMode, or Quest verification.
- Real local Ollama PC smoke for drone and panel-kit reached check_socket -> approval -> guide -> attached_after_approval. Scenarios are synthetic PC evidence.
- Empty/sentinel operation target IDs remain null; all-missing target-order composition withholds the target-order fragment and returns insufficient-information.
- Loopback TLS benchmark was rerun with 100 fresh vs. one reused connection for 100 requests. See [raw data](docs/loopback-tls-transport-20261219-r100-reuse-final-v3.json).

## Register status

Three registers remain separate: development master declares 221 parent items (58/61 displayed checks, 3 open, 160 not individually enumerated); research checklist 92/191; evidence ledger 224 rows (52 evaluated, 155 partial, 14 external-wait, 3 unimplemented). No row-level crosswalk exists. See [audit JSON](docs/master-register-audit-20261219.json) and [reconciliation](docs/master-register-reconciliation-20261219.md).

## Remaining PC/device boundary

The visible open checks are arbitrary-axis Unity execution, remote/LAN network-path overhead, and Unity JsonUtility/EditMode/PlayMode/Quest validation. Unity Editor entitlement is unavailable; do not repeatedly launch it. Complete PC-static work where possible and leave hardware checks explicitly pending. Final research evaluation, large comparison studies, and paper writing remain held.

## Current artifacts

- [Purpose-context data manifest](docs/purpose-context-selection-smoke-20261219-data-v6.json): 23 replay rows, 3 operations, all operation target IDs unavailable, source acquisition timestamp and work-definition references absent.
- [C# static smoke record](docs/unity-csharp-static-smoke-20261219.json)
- [TLS loopback measurement](docs/loopback-tls-transport-20261219-r100-reuse-final-v3.json)
- [Ollama PC smoke](docs/ollama-pc-e2e-smoke-20261219-target-id-rejection-final.json)

## Documentation recovery note

A PowerShell encoding round-trip damaged the text encoding in this session for this file and the three current reports (`docs/progress-20261219-latest.md`, `docs/development-master-list-20261217.md`, and `docs/workflow-ai-guard-closeout-20261218.md`). These were rebuilt as readable current-state summaries. The 58/61 aggregate is retained, but the individual labels and some historical narrative from the prior untracked master/report files could not be recovered from Git.
