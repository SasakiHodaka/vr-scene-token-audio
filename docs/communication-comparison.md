# 共通処理と依存関係の比較（P1〜P3、P4雛形）

2026-10-28。ユーザーの最新方針により、細部の設計確定を待たず、既存コードを使うローカル実装と動作検証を優先しました。正解ラベル・既存評価JSON・P0の12場面JSONは変更していません。

## 実行

Unityで同じプロジェクトを開いていない状態で、リポジトリ直下から実行します。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\Run-CommunicationComparison.ps1
python -m unittest discover -s Tools/tests -v
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\Run-UnityTests.ps1
```

Pythonは標準ライブラリのみ。P0の検証器を通してからC#共通形式に変換します。変換後はUnityメニュー `Scene Token Audio > Run Communication Comparison` でもCSVを再生成できます。Python変換のみ行う場合：

```powershell
python Tools/export_comparison.py docs/fixtures/scenario-design-v0.1.json --output-dir SceneTokenLogs/communication-comparison
```

生成先は `SceneTokenLogs/communication-comparison`。development/researchそれぞれのinput.json、rows.csv、decisions.csv、summary.csvとexport-info.jsonを出します。同名出力は置き換わります。入力は読み取り専用で扱い、元データのSHA-256を変換後データに保存します。

## P1：共通入力・出力

`CommunicationInput` は発話ID・話者・本文、参加者、更新後工程スナップショット、発話・操作履歴、空間観測、観測した状態変化を持ちます。必要受信者や正解根拠は比較ケース側に分け、解釈器へ渡しません。現在の設計JSONには測定済みの空間状態がないため、変換時は空配列にして値を作りません。

イベントはPython変換時に一度だけ適用し、各方式へ同じ更新後状態をコピーして渡します。担当変更は発話前のものを反映し、発話直後の同時刻の状態変更をその報告に対応するものとして扱います。後の行動・別時刻の状態変更を発話時点の入力へ漏らしません。この対応付けは暫定実装で、一般的な多発話イベント同期ではありません。

`CommunicationResult` は解釈、受信者、Deliver / Suppress / Clarify / Unavailable、理由と処理時間を返します。既存DTOは方式・解釈器・選択器の間でコピーし、解釈器の入力変更が選択に影響しないようにしています。実際の音声再生・音量変更は行いません。

## P2：発話解釈と受信者選択

- `IUtteranceInterpreter`：対象工程、明示的な依頼先工程、意図、確信度、不足情報、理由、解釈器IDを返す。
- `RuleSpeechInterpreter`：日本語・英語の限定した工程名・依頼・異常・完了の語句に対応。対象を一意に決められなければ確認要求。指示語は直前発話の観測工程を使う限定的な文脈ルール。
- `ICommunicationRecipientSelector` / `RuleCommunicationSelector`：解釈と最新担当・工程状態から受信者を決める。明示依頼や要求・警告は対象担当へ配信し、話者を除く。
- 依存関係ありでは、対象工程に対応する状態変化について既存 `RecipientSelector` のProposedを再利用し、後続工程担当を追加する。なしではこの展開をしない。他の処理は共通。

旧5方式そのものの比較とは別の選択器です。明示依頼があるときも後続展開で余分な相手を追加する可能性を残しており、正解に合わせて枝刈りしていません。依存関係を使う効果が常に改善になるとは仮定しません。現在の語句ルールは一般的な意味理解・音声認識ではありません。確信度1はルール一致の値で、確率として校正していません。

## P3：比較CSVと未承認データ

|出力|内容|
|---|---|
|development-input.json|構造検査を通った通常時8場面。未承認の候補正解も開発試験用に保持|
|research-input.json|P0で評価可能とされた通常時場面だけ。現在0件|
|*-rows.csv|場面×方式×話者以外の受信者。必要性・選択。正解未確定はN/A|
|*-decisions.csv|場面×方式。解釈、受信者、提示判断、理由、AI実推論有無、処理時間|
|*-summary.csv|方式別micro TP/FP/FN、Precision/Recall/F1、不要提示率、見逃し率、時間中央値・p95|
|export-info.json|件数、スキップ理由、入力内容の確認事項|

developmentは候補ラベルを使う動作確認で、研究結果ではありません。researchはPythonの承認判定とC#のreviewed・確認根拠・評価可能フラグの両方を必要とします。ラベルを自動で承認しません。S08は判断を記録しますが正解未確定なので精度集計には含めません。S09〜S12はP5の対象としてスキップし、通常時の発話結果を作りません。

不要提示率＝FP/(TP+FP)、見逃し率＝FN/(TP+FN)。分母0はN/Aです。全0件のresearchもヘッダーとN/Aの集計を出します。excluded_casesはその入力ファイル内で除外した件数で、Python変換前の全12場面との差はexport-info.jsonを参照します。

時間はウォームアップ後のCPU経過時間です。interpretation_msは解釈呼び出し、selection_msは選択呼び出し（工程モデル構築を含む）、total_msは入力検証・コピーを含む全体。DSP・音声開始・通信時間は含みません。decisions.csvへ場面×方式あたり1行で記録します。各方式の解釈も個別実行するため、将来非決定的なAIで要素別比較する際は解釈固定または反復条件が必要です。

### 確認した開発結果

8場面×2方式＝16判断、受信者別32行。7場面を候補正解で集計し、S08は集計対象外。

|方式|TP|FP|FN|Precision|Recall|F1|
|---|---|---|---|---|---|---|
|依存関係なし|5|0|1|1|0.8333|0.9091|
|依存関係あり|5|1|1|0.8333|0.8333|0.8333|

FPはS01でCを追加したことによります。これは候補正解Bとの不一致であり、Bだけが確定正解という意味ではありません。

FNはS07。既存P0 JSONではtrigger本文が直前のBの「このコネクタを挿します」と重複し、文書の「それ、まだ挿さないで。向きが逆です」と一致しません。入力は修正せず、確認事項をexport-info.jsonへ記録しました。このFNを文脈ルール・AIの性能と解釈しません。文書側の要求文を与えた独立した単体テストでは、文脈ルールがBを選ぶことを確認しています。

## P4：外部AIなしのアダプタ雛形

`AiSpeechInterpreterAdapter` に `IAiSpeechBackend` を注入できます。未接続・失敗・空結果ならUnavailableで、暗黙のルール代替を行いません。オフラインのテストバックエンドを差し込み、実AI推論フラグfalseのまま接続できることを検証しました。標準の比較ランナーはルールだけを実行します。

外部API、モデル、APIキー、実AI推論は未導入です。識別と実推論フラグは実装者の接続契約です。実接続では待機上限・非同期処理・キャンセル・出力検証と、実推論の実行記録が必要です。AIの改善効果は未検証です。

## 残作業

P1〜P3はローカルの実行基盤として実装・実行済みです。候補正解のレビュー、S07不一致の正式な扱い、一般的な操作履歴の構造化、実空間観測、AI実接続、警告の期限・重複抑制・再警告、Photon/Voice・Quest接続は残ります。VR統合・実機検証・研究効果の実証は未実施です。
