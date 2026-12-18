# Scene Token の目的別選択と工具準備状態 (2026-12-18)

## 変更

`scene_token_contract_composition.py` に、初心者 (`learner`)、熟練者 (`expert`)、AI (`ai`)、観察者 (`observer`) の要求既定値を追加した。初心者スキルが `experienced` のときは熟練者と同じ証拠レベルへ移る。共通の Scene Token と fragment schema を保ち、目的・対象は共通のまま、既定の情報精度と証拠転送量を変える。さらにタスク (`assembly` / `inspection` / `repair`) と段階 (`before` / `during` / `after`) が既定値を具体化する。要求に `precision` または `proof` が明示されていれば、その明示値を優先する。`decisions[]` には受信者・タスク・段階・明示要求のどれが各値を選んだか記録する。

|受信者|位置情報の既定|根拠の既定|狙い|
|---|---|---|---|
|初心者|XYZ|state|操作に使う現在値を簡潔に渡す|
|熟練者|XYZ|root|確認・判断用に根拠記録を含める|
|AI|XYZ|root|推論入力の根拠を追跡できるようにする|
|観察者|side|reference|低精度の要約と遅延検証可能な参照を渡す|

|状況|履歴精度|根拠|用途|
|---|---|---|---|
|組立中|target-order|受信者既定|簡潔に作業順を把握|
|修理中|timed|root|失敗前後の操作と根拠を確認|
|作業前|target-order|受信者既定|短い準備用の工程順|
|作業後|timed|root|実行記録を時刻・根拠付きで監査|

上表はPC実装上の初期ルールであり、選び方の有効性や通信コストの優位性を実験で確定したものではない。明示された `precision` / `proof` はタスク・段階・受信者の全既定値より優先する。

## 複数問題の優先順位

`pc_support_loop.py` は、一致する AssemblyDefinition ID/version と利用可能なDAG進捗がある場合、失敗候補を `prerequisite_blocked`、`misattached`、`active_phase`、`ready_phase`、その他の工程、定義外の順で順位付けする。同じ影響区分では現在のトリガー・観測鮮度・時刻を使う。定義が不一致または未取得なら全候補を `unknown` とし、現在のトリガー・観測鮮度へ戻す。これは候補の熟練者向け順位であり、候補を自動承認したり因果効果を主張したりしない。

これは利用側の情報選択ポリシーであり、4層 Scene Token 自体の別スキーマではない。観測がない、古い、証拠が取得できない場合は fragment を作らず、判断を保留する。受信者既定の妥当性や通信量は PC 統合上の実装確認段階であり、研究評価で最適性を実証したものではない。

## 作業定義の工具要件

`AssemblyDefinition.tools` と `AssemblyStep.required_tools` を追加した。既存 JSON は両項目を省略でき、旧定義のロード互換性を維持する。工程が要求する工具は定義済み ID のみを許す。Scene Token の `tool_states` は観測値として扱い、工程の実行可能判定には `available`、`evidence_id`、`observed_at_s`、`valid_until_s` が揃い、証拠IDがToken内のイベントIDに結び付き、Token時刻に対して観測済みかつ有効であることを要求する。

- 状態なし・証拠なし・有効期限切れ・未来時刻: `tool_blocked_steps[].unknown_tools`
- 有効な観測で未所持: `tool_blocked_steps[].missing_tools`
- 要求工具がすべて有効な所持観測: `ready_steps[]`

工具要件のない従来工程には追加の観測を要求しない。現在の panel-kit / drone fixture に工具要件を推測で書き足してはいない。正しい工具を確定できる作業定義が提供された時点で登録できる。

## 検証

- `test_scene_token_contract_composition.py`: 9 tests passed。受信者別の精度・根拠既定、タスク/段階別の履歴選択、明示指定優先、共通目的・subject、情報不足時の hold を確認。
- `test_pc_guidance.py`: 13 tests passed。工具状態なし、有効所持、期限切れ、明示的未所持、定義 JSON round-trip、未定義工具拒否を確認。
- `test_pc_assembly_workflow.py`: 6 tests passed。
- 以上の合計: 26 targeted tests passed。
- `test_pc_receiver.py`: 7 tests passed。工具状態の4層Tokenから熟練者DTO・Unity配送DTOへの保持を確認。
- Unity Editor / Quest はこの PC セッションで稼働していないため、Unity 表示・実機の工具観測は未検証。

実際の合成選択結果: [受信者別Scene Token例](purpose-selection-example-20261218.json)。同じ対象 `A`・目的 `position` に対し、初心者は `xyz/state`、熟練者とAIは `xyz/root`、観察者は `horizontal-side/reference` を選択した。共通のversion付きfragment contractを使う。DAG順位の実例は [複数失敗の順位例](workflow-priority-example-20261218.json)。データはいずれも合成ユニットテスト由来。

同一の保存済みUnity自動観測ログから再生成したタスク/段階別の実出力は [選択スモーク](purpose-context-selection-smoke-20261218.json)。組立中 `target-order/state`、修理中 `timed/root`、作業前 `target-order/state`、作業後 `timed/root` を得て、判断記録にはそれぞれ `recipient_default` / `task_default` / `stage_default` を保存した。これは合成/replay PCデータであり、利用者の最適な情報要求を示す評価結果ではない。再現コマンド:

```powershell
python -B Tools/purpose_context_smoke.py SceneTokenLogs/unity-observation-automation-v1-final/source-observations.jsonl docs/purpose-context-selection-smoke-20261218.json
```

## 未来状態の提示

`preview()` は AssemblyDefinition の DAG から、現在工程を検証済みで完了した場合に実行可能となる工程を `future_work.candidates[]` として返す。各候補には必要部品、必要工具、前提工程を含める。これは定義に基づく条件付き候補であり、観測事実でも作業者行動の予測でもない。予測根拠、Scene Token の version/sequence/time、有効期限、無効化条件を併記し、現工程が変われば再計算する。将来工程の工具状態は先取りして確定せず、現工程になった時点で観測を要求する。

実データ例: [条件付き将来工程と工具要件](tool-forecast-example-20261218.json)。この例では `base-phase` 完了後の `left-phase` と `right-phase`、必要部品 `left-panel` / `right-panel`、必要工具 `clamp` を提示する。`behavioral_prediction=false` を保持する。

## 研究・台帳上の扱い

Scene Token の役割は、観測された共通状態を保ちつつ、利用目的ごとに必要な精度・証拠・追加取得を選び、情報欠落を明示すること。予測や作業定義は観測事実へ混入させない。受信者既定は初期ポリシーであり、初心者・熟練者間の有効性比較は将来の評価課題。

リポジトリの `docs/research-task-ledger-20261208.csv` は 224 data rows を含み、文書中の「221項目」と一致しない。さらにこの CSV は開発マスターのチェックボックスとは別の研究タスク台帳である。集計値を合算したり、同一の完了率として扱わず、正本の件数を今後確認する。
