# Current implementation note (2026-12-16)

## Transport integration status (2026-12-16)

The PC loop now uses `scene-token-integrated/1` snapshots initially, `scene-token-integrated-delta/1` on subsequent sequence updates, and attaches a `scene-token-checkpoint/2` when an update crosses a 256-sequence boundary. Receiver-side delta application requires the prior token ID and same session. The checkpoint stores current state, sequence and a bounded contiguous event tail; unavailable operation counts remain tagged `not_acquired`. The PC endpoint is tested, but long-run boundary behavior, loss detection, automatic resynchronization and two-device transport are not yet established. See `Tools/scene_token_integrated_delta.py` and `docs/system-integration-regression-20261216.md`.

`Tools/scene_token_interpreter.py` is the shared, label-blind interpretation core. Both `scene_token_integrated_receiver.py` and the frozen-holdout regression adapter call `interpret_scene_token`; the evaluator-specific query projection remains separate from runtime support generation. It derives pose relations only from explicit current/required values and marks failure cause `unconfirmed`.

The PC route now performs detail request → response identity validation → `apply_detail_response` → independent receiver re-interpretation. The parent serves only an explicit scoped query from its archive; the child never accesses sender rows. Retrieval timeout preserves an information-limited response.

Full implementation evidence and sample Token/output: `docs/runtime-interpreter-integration-20261216.md`.

## 目的別の採用・省略条件

|用途|必要条件|省略できる範囲と失敗時の扱い|
|---|---|---|
|現在の状態復元|部品ID、同じ座標系の位置・姿勢、取付関係、時点・版|完全状態があれば過去の軌跡を省ける。複数接続の復元には全辺が必要|
|経過の理解|照会する区間の順序、対象、根拠|最初と最後だけを問うなら中間を省ける。途中対象は版付き履歴へ照会|
|停滞判定|同じ時計の操作間隔|閾値の超過有無のみなら最大間隔で足りる。発生位置や回数には各時刻が要る|
|発話対象|明示対象と先行文脈|対象が明示済みなら注目・操作を対象判定から外せる。曖昧なら確認する|
|支援判断|対象、直前の状態、助言履歴|再提案を区別しない課題だけ履歴を省ける。欠測を未支援と断定しない|

[配置試験](docs/placement-plan.md) は試行につき一版。実時間では版・試行・時計の照合を必要とする。[独立受信](docs/pc-recovery.md) は最新状態優先と連続履歴優先の2モード。[Unity表示](docs/receiver-unity.md) は受信成功後のファイルを読む。

## 2026-12-16　目的別に取得する項目（PC試験範囲）

|契機|必須の観測|必要時の追加情報|
|---|---|---|
|把持・解放|時刻、動作、対象ID|全順序、部品別回数|
|姿勢更新|時刻、対象、位置、回転|直近2点と取付先座標、速度は導出|
|取付・取外し|動作、対象、取付先|直前の姿勢と拒否理由|
|発話確定|時刻、原文、明示対象または不明|直前発話、確認後の文面|
|支援決定|対象、助言、観測版|根拠、承認、解除後の操作|

[独立受信](docs/pc-receiver.md) は完全状態の配送番号と観測連番を区別する。[転移試験](docs/transfer-plan.md) は固定の試行IDで照会するオフライン投影。上の設計項目すべてを送信する実運用形式ではない。

# PC双方向支援のScene Token

既存 `pc-support/1` はPC模擬とUnity観測を同じ取得処理に通す互換形式。試行ID、時計ID、座標系、連番、観測列の版、時刻、最新イベント、状態、追跡、発話、差分を持つ。観測時刻は有限数かつ非減少、試行・時計・座標系は列内で一定とする。元観測と根拠IDは別途保存し、欠測は `valid` で示す。

`Tools/pc_scene_token.py` の `scene_token_view` は `pc-scene-token-view/1` として `observation` と `inference.forecast` を分ける共通インターフェース。観測側は既知の観測由来フィールドのみを許可し、未知のフィールドを取り込まない。両ビューは元Tokenから独立したコピー。既存画面互換のため、送信形式のトップレベル `forecast` は残す。`facts` は観測ビューのみを読み、予測を根拠や観測イベントとして扱わない。支援候補は別途生成し、版が変われば破棄する。

`forecast` は参考推定であり、正解や実際の行動を保証しない。追跡・状態も取得できた観測の投影であり真値の保証ではない。通信は同一PCのループバックで、別端末の認証・時計同期・再同期は未実装。人への効果、長時間負荷、実ネットワーク障害は未検証。Unity側の形式は変更しない。
\n## Unified Scene Token composition proposal (2026-12-16)\n\nThis is a staged information-placement proposal integrating pc-support/1 with F2/S5. It is not a claim that every field is already present in the wire schema.\n\n| Layer | Information | Update | Expiry/omission | Notes |\n|---|---|---|---|---|\n| Always-on base | Part IDs, latest pose/attachment state, task/session IDs, observation time | Each state observation | Replace with next complete state; invalidate on frame or part-set mismatch | Observed facts; minimum for reconstruction |\n| Always-on history summary | Part-ID order spine, compact speech context, event references | On operation/speech events | Reset at session boundary; spine cap/checkpoint/compression undecided | Distinguish inferred speech target from observed target |\n| Situation-dependent | Failure/evidence, stalled interval, stage transition, utterance/target/status, support instruction/outcome | On relevant events | Remove after resolution/expiry; separate from audit-log retention | Label inferences and attach evidence IDs |\n| On-demand detail | Per-part operations, intermediate states, ASR detail, evidence event body | On receiver request | Abstain after request or ledger TTL expires | Compare reference, self-contained, receiver-cache modes |\n\nCurrent F2/S5 carries both speech_context and speech_summary, so wire-payload redundancy remains despite functional integration. Consolidate compatibly and remeasure. Long spines grew linearly; checkpoint/per-part summaries need separate evaluation.\n
### Long-session envelope and field lifecycle

The experimental scene-token-long-session-sync/1 envelope carries session_id, monotonically increasing sequence, and observed operation deltas (event_id, part_id, target_id, action, observation time). scene-token-checkpoint/2 carries session ID, applied_sequence, current state, per-part operation counts, and the retained exact-order tail. A receiver rejects foreign sessions, buffers bounded out-of-order deltas, ignores identical duplicates, rejects conflicting duplicates, and applies an authoritative checkpoint after a gap. Checkpoints may advance state but must not rewind it.

| Field family | Purpose/type | Generate/update | Send/retention | Delete/missing behavior | Evidence |
|---|---|---|---|---|---|
| Identity | Session/frame strings and monotonic integer sequence | At session start; advance per accepted event | Every delta/checkpoint; retain for session | New session invalidates cache; reject wrong session | Observed identifiers |
| Base state | Part-keyed numeric pose and observed attachment relation | Valid state observation | Initial snapshot/checkpoint; changed fields if delta schema supports it | Replace on full snapshot; never fabricate unavailable state | Observed; pose not benchmarked here |
| Order spine/tail | Ordered event references and target IDs; bounded exact recent tail | Operation event | Delta per event; checkpoint has at most 256 recent events in this prototype | Older exact order requires sender archive or abstention | Observed operations |
| Summary | Per-part integer counts/current target | Accepted operation | Checkpoint and relevant summary updates | Reset at session boundary; absent count is not implicitly zero | Derived from observations |
| Situation/evidence | Failure, stall, speech, support action, evidence IDs/status | Relevant event or explicit inference | Situation event; inline root or resolvable reference | Expiry/miss is retrieval_failed; never silently select target | Root and inference kept separate |
| On-demand detail | Event body/archive range | On request | Request/response; source retention is separate from receiver cache | Expiry/request failure yields unavailable response and safe abstention | Real retrieval not tested |

Optional values use tagged status: observed (value included), not_acquired (not collected locally), not_applicable (field does not apply), unknown (collection occurred but could not establish a value), or retrieval_failed (an explicit request failed/expired). Do not collapse these states to JSON null. Inferences additionally carry inferred/abstained, confidence if available, and evidence event IDs; they do not overwrite observed fields.

This benchmark measures compact UTF-8 JSON payload bytes, not heap/RSS, actual link traffic, compression, pose payloads, or Unity behavior. Tools/scene_token_history_sync.py remains a prototype pending integration with pc-support/1.

### Detail request/response pilot (2026-12-16)

The offline prototype in `Tools/scene_token_detail_protocol.py` uses `scene-token-detail-request/1` (session_id, token_id, sequence, requested payload fields, optional event query, request_id) and a matching `scene-token-detail-response/1`. Event queries can filter by event type, part, target, sequence bounds, and returned event fields. The receiver accepts detail only when session, token, sequence, request ID, and returned field set match the outstanding request. The request ID is a correlation/integrity check, not authentication. Archive access stays in the sender-side adapter. This protocol is not yet wired to the independent subprocess or localhost HTTP endpoint.

In the single-case pilot, E retrieves event/evidence details and F sends all fixture observations available at the captured timestamp. Both produced the same level-2 support candidate as D. This case did not need detail; the bytes quantify the cost of providing it. A subsequent 12-case structured development matrix assigned one past-operation query to scoped E retrieval; it requested one matching event and returned only that event. This remains a synthetic offline fixture test. Retrieval failure, timeout, reconnect, and live transport remain untested.


## Integrated Scene Token v1 candidate

The provisional four-layer common contract is documented in docs/scene-token-integrated-v1.md and specified by docs/fixtures/scene-token-integrated-v1.schema.json. It preserves scene-token-unity-observations/1, scene-token-collaboration/1, and pc-support/1 as source wires. Tools/scene_token_integrated.py adapts all three; Tools/pc_receiver.py accepts --integrated-out as a sidecar output, mutually exclusive with the legacy Unity DTO. F2 order and speech summary are projected into the history/situation layers. scene-token-checkpoint/2 can be attached with apply_checkpoint_view; this is still local contract handling, not live checkpoint transport. Tagged status distinguishes observed, not_acquired, not_applicable, unknown, and retrieval_failed. See the contract document for source-scope labels and limitations.

The PC support loop now serializes `scene-token-integrated/1` as its localhost `/integrated-token` request and forwards it to a persistent `scene_token_integrated_receiver.py` subprocess. That receiver process sees only the integrated JSON line: it restores state, derives observed facts and a separately tagged speech-target inference, and returns a rule-based support candidate with evidence IDs and an approval requirement. The parent retains the old `pc-support/1` view for display/compatibility and verifies that the transmitted token matches the active capture, but the support fact and AI/rule input come from the child process output. Count questions whose data are absent return a need-more-information response; they do not query the sender's history. This remains same-PC synthetic HTTP plus subprocess transport, not Unity/Quest wire exchange or delta/checkpoint transport.

The PC adapter's layer-1 scene projection is restricted to current points, current processes, timestamp/gap metadata, attachments, and rotations. The rolling scene event list and speech state are excluded from `base`; failure and speech context belong in `situation_dependent`, with detailed events in `on_demand_detail`. This boundary is necessary for meaningful layer ablation. A one-case author-created development probe found that B (base) and C (base+history) could not resolve the deictic target, while D (through situation-dependent) could identify `magnetic-leg`, cite the operation/refusal/utterance event IDs, and produce a level-2 clarification. This is not an independent evaluation; E/F were not evaluated because the fixture lacks a detail response and complete observation archive.
# Scoped detail retrieval over the local PC receiver route (2026-12-16)

`POST /detail-request` accepts the `scene-token-detail-request/1` body defined in `Tools/scene_token_detail_protocol.py`. The active integrated token's `session_id`, `token_id`, and `sequence` must match exactly. The server filters the session archive using the requested event type, part/target ID, sequence bounds, and allowed event fields; the receiver-side client applies the response only when request ID and all token identity fields match. The receiver receives the filtered response and never opens `observations.jsonl`.

Current scope: loopback HTTP and synthetic PC workbench only. It does not yet implement timeout/failure retry policy, reconnect recovery, two-device authentication, or automatic escalation from a support candidate to a detail query. The server retains the sender-side archive as the authoritative source.

The runtime interpretation contract is narrower than the generic evaluation scenario fields. The actual standalone receiver currently recognizes its runtime `latest_event` / `failures` / speech-context arrangement; it does not yet interpret arbitrary scenario `relations` such as target poses. Keep runtime outputs separate from the structured A–F information-availability evaluator until an adapter is explicitly implemented and tested.
# Incremental capture and loopback bridge addendum (2026-12-16)

The capture adapter now has an incremental path for observation-packet reduction. It applies newly appended sequence-contiguous Unity events through `ObservationTokenBuilder` and keeps the canonical full `produce()` implementation as a correctness oracle. The reducer rejects sequence gaps, cross-session changes, backward timestamps, and late events that would rewrite earlier time bins. The current PC capture pipeline still performs other full-history operations (including F2 composition and some row validation/fingerprinting), so only packet projection has been made incremental so far.

The Unity bridge is a same-PC loopback transport: Unity Recorder JSON lines are POSTed to `/unity-observation`; approved support deliveries are polled from `/unity-support-poll` and written into the existing support-view inbox. Python binds to `127.0.0.1`; a Quest or other host cannot use this endpoint. Multi-device authentication, TLS, reconnection policy at WAN/LAN scope, and Unity runtime verification are not implemented.
