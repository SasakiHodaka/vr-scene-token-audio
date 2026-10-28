# ローカル再生評価とプレビュー

2026-10-27。外部API・Photon・Questを使わず、判定ロジックを再現して比較するための入口です。

## 実行

Unity 6000.0.58f2で、ほかのEditorが同じプロジェクトを開いていない状態で実行します。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\Run-LocalReplay.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\Run-UnityTests.ps1
```

Unityメニュー `Scene Token Audio > Run Local Replay Evaluation` からも実行できます。出力は `SceneTokenLogs/local-replay/` です。同じ名前の出力を置き換えます。保存したい試行はフォルダーごと退避してください。

|出力|内容|
|---|---|
|warning-rows.csv|13観測×2条件の26行。独立正解、判定、判定種別、予測侵入時間、実際の危険時刻、判定時点の先行時間、CPU時間|
|warning-summary.csv|先読み有無ごとのTP/FP/FN、Precision/Recall/F1、不要警告率、CPU時間中央値・p95|
|recipient-rows.csv|8場面×5方式×話者以外の2人＝80行。受信者別の必要性と選択|
|recipient-summary.csv|既存5方式のmicro集計、選択CPU時間中央値・p95|
|warning-input.json / recipient-input.json|その実行で使用した全入力・ラベル・設定のコピー|
|run-info.txt|Unityバージョンと計測対象の説明|

処理時間はウォームアップ後の単発選択時間です。同一選択のCPU時間を受信者別行に繰り返すため、行を単純合計して処理時間を求めないでください。入力と選択結果は再現可能ですが、CPU時間は実行ごとに変動します。小さな合成データなので、性能の一般化や統計的比較には使いません。

## 画面で確認

`Assets/Scenes/LocalResearchPreview.unity` を開いてPlayします。

- Previous/Next sample：位置・速度・機器状態・独立正解・警告判定を切り替えます。
- Predictive：先読み有無を切り替えます。
- Auto step：1秒ごとに次の記録へ進みます。記録時刻間隔の再現や物理シミュレーションではありません。
- Test cue：初期状態は無音。オンにすると警告サンプルを選ぶたびに合成音を鳴らします。音声指示や製品用警告音ではありません。
- Previous/Next case：既存5方式の選択と独立正解を比較します。

右側の球マーカーが対象者、黄色の3円が半径1mの危険球境界、中心の棒が機器の目印です。机上のサンプル表示であり、組立操作や3人同時接続のシーンではありません。

再生成する場合はメニュー `Scene Token Audio > Create Local Research Preview`、または次のコマンドを使います。生成シーンを同名で置き換えるので、手編集したシーンは別名で保存してください。Build Settingsの既存シーン一覧は変更しません。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\Run-LocalReplay.ps1 -CreatePreview
```

プレビューには生成時点のデータが埋め込まれます。JSONを変更した後は再生成してください。

## 独立ラベルと既知の失敗

### 2026-10-28 予備確認用チェックリスト

Unityで `Assets/Scenes/LocalResearchPreview.unity` を開いてPlayし、Gameビューで以下を確認します。以下の期待値は入力とコードの照合結果であり、人による表示・聴取確認の結果ではありません。

|操作・場面|確認する期待値|
|---|---|
|開始直後|`approach`、t=0、位置(3,0,0)。Predictiveオン、独立正解True、PredictedApproach。Test cueオフで無音|
|同じサンプルでPredictiveオフ|独立正解False、Decision None。対象者の位置は変わらない|
|PredictiveオフでNext sampleを2回|t=2、位置(1,0,0)。危険球境界上、独立正解True、InsideHazard|
|Predictiveオンでturn-awayのt=0へ進む|独立正解False、PredictedApproach。既知の不要警告|
|turn-awayのt=0.5へ進む|位置(1.5,0,0)、速度(1,0,0)、独立正解False、Decision None|
|Test cueをオンにしてapproachのt=0を選ぶ|Predictiveオンなら短い合成音。オフならDecision Noneとなり音を停止。最後にTest cueをオフへ戻す|
|Next caseでsame-process-requestへ進む|必要受信者B、TaskAwareはB、Proposedは(none)|
|Next caseでunchanged-safety-warningへ進む|必要受信者C、TaskAwareはC、Proposedは(none)|
|Auto step、Pause、Previous/Next sample|Auto stepは約1秒ごとの記録切替。Pauseと手動切替で自動送りが止まる|

確認後は `docs/validation.md` に確認者・日付・画面サイズ・音声出力先・不具合の場面を記録します。確認音が聞こえたことから、音声開始時刻や警告期限達成を推定しません。

### 3事例の入力・実装レビュー（2026-10-28）

- `turn-away` のt=0は、`approach` のt=1と位置・速度・機器状態が同一です。現在の入力だけを使う決定的な判定器は両者を区別できません。将来の引き返しを含む軌跡に基づく不要警告ラベルとして保持し、オンライン時点で不合理な判定だったとは断定しません。単に待って再観測する対策は警告の遅れとの交換条件があります。
- `same-process-request` はCから配線担当Bへの要求、`unchanged-safety-warning` はAから安全確認担当Cへの警告です。両者とも対象工程はInProgressで、状態変化はありません。必要受信者の指定には用途上の説明が付いていますが、発話本文や具体的な行動指示は未収録です。第三者のラベル検証前に、何を依頼・警告し、誰が何をするかを入力に補う必要があります。
- 旧Proposedの仕様を変更して失敗例だけに適合させず、次の通常時4方式の設計では「対象工程の担当者への要求」「状態変化なしの警告」を明示的な評価条件にします。警告の緊急経路への振り分けには、SpeechIntent.Warningだけでなく危険条件・期限の定義が必要です。

現入力には、前提工程がPendingのまま後続工程がInProgress/Completedとなるスナップショットもあります。選択器の単体比較用の合成状態として扱い、実行可能な組立手順・作業シーンの検証には流用しません。

入力は `docs/fixtures/` のJSONです。ラベルは作業上の利用者・軌跡上の接触時刻を考えて手で設定し、選択器や警告判定器から生成していません。ただし、実装者による合成ラベルであり、第三者や複数評価者による検証は未実施です。

警告の正解は2条件で異なります。Reactiveは現在の危険領域内滞在、Predictiveは領域内滞在に加えて予告が必要な接近を含みます。Recallを同一課題として単純比較しないでください。共通の危険侵入時刻に対する判定の早さを別途確認します。

- `approach`：t=2秒で境界へ到達。先読みはt=0秒から、侵入判定のみはt=2秒から選択します。
- `turn-away`：t=0秒時点では接近しますが、その後引き返します。先読みの不要警告を意図的に残しています。
- `late-observation`：危険時刻はt=2秒、最初の観測はt=2.5秒です。先行時間は-0.5秒となり、負値を隠しません。
- `same-process-request` と `unchanged-safety-warning`：状態変化がない必要情報を現Proposedが見逃します。改善前の失敗例を保持します。
- `before-assignment` / `after-assignment`：同じ完了報告に対するB→Cの担当変更を比較します。

現在の合成入力では、警告はReactiveがTP=4/FP=0/FN=0、PredictiveがTP=6/FP=1/FN=0です。既存ProposedはTP=7/FP=0/FN=2です。これは入力に対する回帰確認値であり、研究効果の証拠ではありません。

## 計測の範囲

`decision_lead_s` は独立した危険発生時刻−観測時刻です。音声が聞こえた時刻に対する先行時間ではありません。CSVの連続フレームの選択は個別の判定であり、警告通知の回数や危険エピソード数とは異なります。

イベントの状態更新は各方式で重複適用せず、全方式が同じ更新後の工程スナップショットを独立コピーして使います。入力不正はCSV書き込み前に拒否します。分母0はN/Aです。既存Baselineは通常音声を維持して強調者を選ばない方式であり、計画書の全員配信方式ではありません。

未計測：送信量、送受信時刻、音声開始時刻、提示期限達成率、人の反応・聞き取り・作業ミス。未実装：通常時AI、配信4方式、通信、継続観測時の再警告・失効、追跡欠損対応、実際の組立タスク。次は必要情報の見逃し条件の設計と通常時4方式の入出力契約を決め、警告の有効期間・再警告とローカル音声提示の計測へ進みます。
