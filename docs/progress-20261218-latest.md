# 開発進捗ビュー — 2026-12-18

Latest PC milestone plus the domain-readiness continuation: [PC development milestone report](pc-development-closeout-20261218-90pct.md).

Latest workflow-aware AI guard, common four-layer projection, task/stage selection and forecast freshness: [closeout and progress visualization](workflow-ai-guard-closeout-20261218.md). Provisional estimate remains **90.5%**; Python suite **621/621 passed**; local Ollama drone and panel-kit integration passed after the selection change.

Current master-register reconciliation: [three separate registers and audited counts](master-register-reconciliation-20261218.md). Latest expert forecast freshness and safe history-reference UI: [PC browser capture](forecast-freshness-expert-20261218.png).

## 全体

```text
実機検証前のPC開発目標 92.6%
現状 90.5%   ████████████████████████████████████░░░░  目標まで 2.1pt
前回報告 87.4% → 今回 90.5%   (+3.1pt、分野別率の暫定算術平均)
```

Latest PC continuation preserves AssemblyDefinition-derived work requirements inside `base.processes.active_work_requirements` and restores them independently. Definition/version mismatch is held as unavailable and prevents stale requirement data from reaching the candidate. Purpose selection now also applies task/stage defaults and records the selection basis; see [replay output](purpose-context-selection-smoke-20261218.json). Local Ollama drone and panel-kit smoke scenarios again reached approval, learner delivery and `attached_after_approval`; see [final artifact](ollama-pc-e2e-smoke-20261218-forecast-freshness.json). This adds no physical-device evidence, so the estimate remains unchanged.

## 分野別の暫定見積もり

```text
Scene Token           99.5%  ████████████████████████████████████████░
通信・リアルタイム性    98%  ███████████████████████████████████████░
初心者側VR環境        76.5%  ███████████████████████████████░░░░░░░
熟練者側支援環境      89.0%  ████████████████████████████████████░░░
AI・音声・学習機能    89.3%  ███████████████████████████████████░░░░░
```

5分野の単純平均は90.5%。初心者側は、位置と姿勢の補正、部品原点の目標表示、期限切れ案内の解除、Unity配送DTOの実DLLコンパイルを確認したため76.5%へ更新。熟練者側は、複数の観測問題の選択、優先順位の根拠表示、選択したイベントIDを支援と履歴へ結び付け、さらに実行可能工程・工具準備・前提不足をブラウザーで区別表示したため89.0%へ更新。AI・音声・学習は、受信プロセス復旧に加え、60回の連続Token配送で6回の強制終了と1回の応答タイムアウトを注入し、7回復旧・sequence欠落0を確認したため89.3%へ更新した。比率は研究評価や支援品質の実測値ではない。

## 今回増えた実装

|対象|結果|確認範囲|
|---|---|---|
|初心者・熟練者・観察者向け情報選択|同一Scene Token形式で精度・根拠レベルを切替。明示要求を優先し、選択理由を記録|合成PCデータ、Python統合テスト|
|必要工具の作業定義|AssemblyDefinitionに工具カタログと工程別要件を追加|Python定義ロード・工程状態テスト|
|工具準備状態|イベント証拠、観測時刻、有効期限を要求。明示不足と未確認を分離|4層投影・熟練者DTO・Unity JSONのPCテスト|
|複数失敗の優先順位|DAG前提不足、誤取付、現在工程、観測鮮度の理由を保存。別問題が上位なら初心者候補を保留|定義一致/不一致、同時失敗、AI競合のPC回帰|
|ドメイン知識からの条件付き先読み|次工程候補、必要部品・工具、根拠、有効範囲を表示。観測事実・行動予測と明確に区別|合成panel-kit DAGのPythonテスト・JSON。将来工程の工具実状態は未確定|
|先読み候補の更新失効|token version/sequenceが変われば現候補を破棄し再計算する契約を追加|Python回帰テスト・合成JSON|
|ドローン工程の汎用DAG接続|既存シミュレータイベントをgeneric AssemblyDefinition/DAG Sessionで復元|PC統合回帰で完了・active・readyの投影を確認|
|汎用工程エンジンと複数問題のPC完了|順序・並列工程・再試行・detach・Session再開、別panel-kit、複数問題競合の保留を確認|PCテストのみ。実機は未検証|
|4層のライフサイクル契約|取得、更新、配信、保持、欠落状態と必要時詳細取得を実装/schema/testsに照合|契約文書とPython回帰。実通信・実機保持は未検証|
|実Ollama二シナリオ統合|drone/panel-kitで観測→qwen3:4b→候補→承認→位置姿勢付き初心者配送→正取付→Support ID結果→独立受信を通過|合成PCシナリオ。JSON実測ログ保存。実機/実音声ではない|
|Unity受信側DTO|ready/unknown/missing工具情報のC#フィールドとEditModeテストを追加|静的変更のみ、Editor実行なし|
|熟練者向け工程準備表示|現在実行可能な工程、必要工具の未観測/観測済み不足、前提工程待ちを別表示し、工具根拠IDを付与|合成DAGのブラウザー統合確認。画面: [工程準備の表示例](workflow-readiness-expert-view-20261218.png)|
|独立AI受信プロセスの復旧|異常終了・応答待ちタイムアウトで一度再起動し、検証済み完全Tokenを再送。再起動理由とsequenceを記録|異常終了/timeout注入回帰、全Pythonテスト|
|復旧後の実モデル統合|Ollama qwen3:4bでdrone/panel-kitの候補→承認→配送→取付結果を再実行|[実行JSON](ollama-pc-e2e-smoke-20261218-final-receiver-recovery.json)。両シナリオ合成PCデータ|
|受信復旧の反復診断|60連続Token更新にプロセス終了6回・応答timeout1回を注入。復元sequence欠落0|[再現可能なJSON](receiver-recovery-smoke-20261218.json)、runner `Tools/pc_receiver_recovery_smoke.py`|

## 最新継続分の検証境界

- 現在の暫定平均は90.5%、92.6%の目標まで2.1ポイント。工程準備表示、受信プロセス復旧の反復確認を担当分野に反映した。
- Visible master subset: **51 complete / 3 open (54 shown)**。これは221項目全体の完了数ではない。
- 変更後のPython全体テスト **611/611 passed**。熟練者向け工程準備route、工具鮮度、受信プロセス異常終了/timeout・反復復旧の回帰も通過。
- ブラウザー表示例は合成作業台。工具未観測、工具不足、工程の実状態のQuest観測ではない。
- この続きの実作業は約35分、前回からの累計は約220分（会話時刻からの概算）。

## 88.2%時点の記録（履歴。現在値は上記90.5%）

- Visible master checks: **41 complete / 1 open**。42件は221項目全体の内訳ではない。
- Master文書は221項目、別CSV研究タスク台帳は224データ行。正本を照合するまで合算しない。
- 工具の実観測生成、Unity EditorでのC#コンパイル・EditMode、Quest・二端末、実通信は未検証。
- 今回は現セッション内で約73分を確認。120分目標には未到達。時間待ちで埋めず、実装した時間のみを計上する。
- Python全体テストは **600/600 passed**。ドローン汎用DAG統合回帰を含む。

詳細: [受信者別選択・工具準備の設計と検証](purpose-selection-and-tool-readiness-20261218.md)、[4層ライフサイクル契約](scene-token-layer-contract-20261218.md)、[条件付き先読みJSON](tool-forecast-example-20261218.json)、[実Ollama二シナリオ統合JSON](ollama-pc-e2e-smoke-20261218.json)。

### Audio retry reliability follow-up

- Fixed the 64-key voice de-duplication window: recently used stream identities now survive churn from short-lived streams. Added a bounded-LRU regression (active stream plus 64 other streams).
- Focused voice regressions: 4/4 passed. Full suite rerun after a transient LAN test disconnect: **602/602 passed**. Progress remains 88.2% because a reliability fix alone does not support a whole point increase.
- Details: [audio stream LRU follow-up](audio-stream-lru-followup-20261218.md).

### HTTP transport overhead diagnostic (P11-11 partial PC evidence)

- Instrumented actual `Session.request()` HTTP sends: request and response header bytes, body bytes, and total HTTP wire bytes are logged separately.
- Ran 100 sequential synthetic `wait` actions through the local PC HTTP endpoint. The record is `docs/http-overhead-smoke-20261218.json`; reproducible runner: `Tools/pc_http_overhead_smoke.py`.
- Measured aggregate: request body 9,500 B; response body 28,804 B; request headers 12,500 B; response headers 23,400 B; total HTTP header bytes 35,900 B; total HTTP bytes 74,204 B. Headers were 48.4% of measured HTTP traffic (35,900 / 74,204).
- This is a local HTTP/1.x synthetic benchmark. It excludes TCP/IP framing, TLS, retransmissions, LAN and Quest. P11-11 remains partial; no wireless or device traffic is inferred. No progress-point increase assigned.
- Full suite before HTTP instrumentation: **602/602 passed**; rerun after instrumentation is required.

### Long-history retrieval development smoke (P04-08 partial PC evidence)

- Added `Tools/pc_history_cost_smoke.py`, using synthetic event archives and the production `fulfill_from_archive` detail-query path; output is `docs/history-cost-smoke-20261218.json`.
- Across 5 repetitions, archive JSON restore / detail lookup medians were: 1,000 events, 2.85 / 5.68 ms (276,121 B); 10,000, 31.20 / 63.72 ms (2,799,338 B); 50,000, 169.72 / 401.37 ms (14,163,605 B). The 50k selective query returned 2 matching records with complete coverage.
- This is synthetic development data and excludes physical disk, Quest/Unity, network transfer, and receiver `apply_detail_response`; it is not the final research evaluation. P04-08 remains partial.

### Latest paired history-window measurement and final verification

The initially recorded full-history timings were produced with an earlier fixture shape and are superseded. The paired record `docs/history-cost-smoke-20261218-paired.json` uses identical inputs for both paths and asserts exact response equality. Results: 1k full/bounded projection 6.24/0.10 ms; 10k 70.80/0.80 ms; 50k 460.88/6.21 ms (98.65% lower bounded-query time). JSON archive restore at 50k was 138.34 ms. Coverage was complete in all cases.

The production detail endpoint now applies bounded contiguous sequence slicing before projecting events. Added a 10,000-row boundary/filter regression. Full Python suite after all code changes: **603/603 passed**. Latest visible master subset: **42 complete / 2 open**. Overall estimate remains **88.2%**; 92.6% PC goal is 4.4 points away. Work remains in progress; Unity/Quest and network-path overhead are unverified.

### 1,000-operation HTTP framing repeat

- Repeated the local HTTP diagnostic at 1,000 sequential operations; record: `docs/http-overhead-smoke-20261218-1000.json`.
- Duration 35.15 s; request body 95,000 B; response body 288,926 B; headers 359,000 B; total measured HTTP bytes 742,926 B. Header share was 48.3% of HTTP traffic. This is an isolated sequential PC smoke, not a throughput, latency, TCP/TLS, LAN, or headset result.

### P16-08 large-history stress evidence (partial)

The existing 3,600-second synthetic session, 50,000-event paired history benchmark, and 1,000-request HTTP trace provide PC development stress coverage. The ledger records P16-08 as partially implemented, not complete: these do not represent an actual long-running VR session, Quest/Unity load, or final research evaluation.

### Final paired long-history result (supersedes earlier timing estimates)

The benchmark now measures independent full and bounded projections on the same restored source rows, keeping the full projected list alive until both measurements finish. Exact response equality and complete coverage are asserted.

At 50,000 synthetic events, full vs bounded lookup medians were: final 10-row window 468.68 / 0.078 ms (99.98% lower); 100-row window 464.73 / 0.120 ms (99.97% lower); 1,000-row window 488.21 / 0.423 ms (99.91% lower). Archive JSON decode remained 137.73–142.38 ms. The finalized five-case data is `docs/history-cost-smoke-20261218-paired.json`; earlier appended timing estimates are superseded. No device, disk, or network inference is made.

- After the voice and history changes, reran the real local `qwen3:4b` integration: drone selected `check_socket` (2,702.34 ms), guide delivered after approval, later attachment observed; panel-kit selected `check_socket` (401.94 ms), guide delivered, attachment observed. Data: `docs/ollama-pc-e2e-smoke-20261218-followup.json`. Both remain synthetic PC scenarios.

### HTTP artifact identity correction

The final 1,000-request run includes its synthetic session ID and sequence range (6–1006), with explicit `null` work-definition identity because the transport workload has no AssemblyDefinition. Canonical artifact: `docs/http-overhead-smoke-20261218-1000-final.json`; byte totals match the earlier aggregate record.

### Final 1,000-operation distribution result

The 1,000-operation artifact with per-request latency and byte distributions is authoritative: `docs/http-overhead-smoke-20261218-1000-final2.json`. Run time was 41.62 s. Median/p95 HTTP route round-trip was 45.36/47.50 ms; request body 95 B median, response body 289 B median, headers 359 B for every transaction, and total HTTP payload 743 B median. The round-trip includes local PC route processing and is not a network-latency or VR-frame metric. Earlier 35.15 s wall-clock and 1000-final artifact are superseded.

### Session resume support-history memory bound

- Session resume now streams `events.jsonl` line by line and trims support history to the latest 100 completed cases while reading. The previous implementation loaded the entire log and accumulated all cases before trimming.
- Regression uses 250 support cases plus malformed JSON, patches `Path.read_text` to forbid whole-file loading, and confirms IDs 150–249 are retained. The existing successful support-history restart case also passes.
- Full Python suite after all production changes: **604/604 passed**. Visible master subset: **42 complete / 2 open**. Overall estimate remains 88.2%; this is a bounded-memory reliability fix, not a claimed multi-point gain.

### Checklist count correction

A direct count of `- [x]` / `- [ ]` entries in the current master file gave **42 complete / 2 open** before the static C# checkbox was added. After adding it, the current direct count is **43 complete / 2 open** (45 displayed checks). Earlier session notes reported larger counts that did not match the actual visible entries; use this directly counted figure. The 221-item master total and 224-row CSV ledger remain separate registers.

- Final post-history-change Ollama smoke: drone and panel-kit both selected `check_socket`, delivered approved guide support, and recorded `attached_after_approval` with local `qwen3:4b`; `docs/ollama-pc-e2e-smoke-20261218-final.json`.

### Static C# receiver compile

The new reproducible runner `Tools/pc_receiver_static_compile.ps1` compiled `Assets/Scripts/SceneTokenAudio/Runtime/PcReceiverView.cs` and `Assets/Tests/EditMode/PcReceiverViewTests.cs` with Roslyn 4.11/.NET 8 against minimal Unity/NUnit API stubs. This establishes C# source compilation only; it does not execute Unity serialization, GameObjects, EditMode tests, or Quest. The Unity runtime checklist item remains open. The temporary assembly and stub source are retained in the Windows temp directory printed by the script.

- Final static C# run also compiled `Assets/Tests/EditMode/PcReceiverViewTests.cs` with the receiver source using Unity/NUnit API stubs. Compilation passed; tests were not executed under Unity.

## 2026-12-18 follow-up — atomic Session replacement

`PcReceiverView.Apply` now validates every incoming part before retiring or clearing the active Session. A malformed replacement snapshot leaves the last valid objects, Session ID and sequence intact; a subsequent valid continuation of the old Session and then a new Session both apply correctly. `Tools/pc_receiver_static_compile.ps1` compiled the production receiver and test file, then invoked the test methods under mock Unity/NUnit APIs: **5 passed / 0 ignored / 0 failed**. This is a local stub harness, not Unity EditMode execution. Unity MCP reports zero connected Editor instances; a direct batch Editor launch was rejected by automatic command review, so no Unity process was started. Current estimate: **99.5/98/73.5/85.5/85 = 88.3%**; visible master subset **44 checked / 2 open**. The 90% target remains open.


### Forecast freshness in the common Scene Token

The situation layer now retains an explicit stale `insufficient_history` abstention reason with both source and current sequence numbers. Stale non-empty behavioral predictions remain `unknown` and are not available for instruction. Integrated-token tests: **12/12**; latest full Python suite: **621/621**. Provisional progress remains 90.5% (2.1pt to the PC target). This is synthetic/PC verification; Unity, Quest and physical tools remain unverified.

Unity 6000.0.58f2 batch import compiled runtime, EditMode/PlayMode test and Editor C# assemblies (6.31 s). The host lacks the `com.unity.editor.headless` entitlement, so no Unity test XML was produced; this is compile evidence only. [Unity attempt record](unity-editmode-compile-attempt-20261218.json).


Current visible development checklist: **57 complete / 3 open (60 enumerated)**. The parent 221 count has 161 unenumerated rows in its source; see [register audit](master-register-reconciliation-20261218.md). Research checklist (92/191) and CSV evidence ledger (52 evaluated / 155 partial / 14 external / 3 unimplemented of 224) are different registers.

## 2026-12-19 data-quality correction

The prior target-order replay is superseded for this fixture because its three 	arget_id values are blank. The corrected output abstains instead of reporting an empty-string target. See [latest correction and progress visualization](progress-20261219-latest.md), [replay artifact](purpose-context-selection-smoke-20261219-null-targets-held.json), and [audit](master-register-audit-20261219.json). Overall progress remains 90.5%.
