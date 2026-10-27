# 作業引き継ぎ

更新日：2026-10-21（日本時間）。この文書とルートの `AGENTS.md` を次回の開始点にします。

## 再開する場所

- 作業ディレクトリ：`C:\Users\acd-pc67\vr-scene-token-audio`
- origin：`https://github.com/SasakiHodaka/vr-scene-token-audio.git`
- 研究の要求：[research-plan.md](research-plan.md)。ユーザーが提示した7項目の計画を保存。
- 仕様：[dependency-audio.md](dependency-audio.md)。比較実験：[experiment-plan.md](experiment-plan.md)。
- 本引き継ぎ作成時点で研究計画変更のコード・文書は作業ツリーに保存済み、未コミット・未pushです。GitHubからcloneするだけではこれらの変更は取得できません。別PCへ移る前には変更をコミット・pushするか、未追跡ファイルを含むフォルダのバックアップが必要です。

再開時に確認するコマンド：

```powershell
Set-Location C:\Users\acd-pc67\vr-scene-token-audio
git status --short
git diff --stat
Get-Content -Encoding UTF8 docs\handoff.md
```

`git diff`だけでは新規の未追跡ファイルの内容を表示しません。`git status`と実ファイルを併せて確認してください。

## 今回までの変更

旧試作は距離・遮蔽・重要度・期限によるBaseline / Always Clear / Adaptiveの3方式です。新計画では工程の状態変化と依存関係から受信者を選びます。旧実装・シーンは回帰確認用に残し、新しい5方式は別クラス群に実装しました。

|場所|内容|
|---|---|
|Assets/Scripts/SceneTokenAudio/Core/DependencyModel.cs|ラベル付きDependencySceneToken、工程状態、3人・8工程の初期DAG、循環・参照検証|
|Assets/Scripts/SceneTokenAudio/Control/RecipientSelector.cs|Baseline / Priority / TaskAware / Dependency / Proposedの選択|
|Assets/Scripts/SceneTokenAudio/Runtime/DependencyAudioExperiment.cs|ローカル聞き手用の音源別強調、状態・担当変更、同時発話、終了・無効化時の音量復元|
|Assets/Scripts/SceneTokenAudio/Evaluation/RecipientMetrics.cs|TP / FP / FN、micro Precision / Recall / F1、不要強調率|
|Assets/Tests/EditMode/RecipientSelectorTests.cs|選択ルール・異常・担当変更・不正入力・指標の試験|
|Assets/Tests/PlayMode/DependencyAudioTests.cs|同時発話・担当変更・終了・方式切替・停止時の音量復元|
|README.md, docs/research-plan.md, docs/dependency-audio.md|研究の入口、計画書、新仕様|
|docs/experiment-plan.md, docs/implementation-plan.md, docs/validation.md|実験設計、実装範囲、検証結果|

新しいC#ファイルのUnity生成 `.meta` もローカルに保存されています。

## 検証済みの状態

Unity **6000.0.58f2**、Windows Editor、batchmode / nographicsで、EditMode **29/29 Passed**、PlayMode **4/4 Passed**。結果は `Logs/editmode-results.xml` と `Logs/playmode-results.xml`。詳細は[validation.md](validation.md)。これらのログはGit対象外なので、別環境では再生成します。

再現コマンド：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Tools\Run-UnityTests.ps1
```

実行ポリシーの指定はこの子PowerShellプロセスだけに適用します。この環境ではUnityテストを実行する際にサンドボックス外実行の承認が必要でした。必要になった時点で通常の承認経路を利用してください。新たなスクリプトや設定変更は不要です。

## 次に着手する作業

まず、ラベル付き入力を5方式で再生してCSVを生成する比較評価器を実装します。VRシーン構築より先に受信者選択を評価可能にします。

1. 発話開始・終了、工程状態更新、担当変更、工程スナップショット、独立した必要受信者集合を保存するシナリオ形式を決める。
2. 通常完了・変化なし・異常と差し戻し・完了済み後続・担当変更・同時発話・無関係工程・状態変化なしの必要発話を含むデータを用意する。正解はタスク上の情報利用から独立に付け、アルゴリズムの出力を転記しない。
3. 各イベントで状態更新を一度だけ行い、同一の状態スナップショットで全5方式を評価する。方式ごとにSubmitして状態遷移を重複適用しない。
4. `scenario_id, utterance_id, mode, receiver_id, required, selected, selection_ms` を出力する新CSV評価器を作る。旧AudioEvaluationLoggerは新形式に非対応なので、暗黙に流用しない。
5. 方式別にRecipientMetricsを集計し、分母0はN/Aとして出す。全方式が同じ入力を使い、担当変更の前後で正解・選択結果が対応することを検証する。

この段階の完了条件：決定的なシナリオ再生で5方式の発話×受信者CSVと集計が出ること、第三者が入力から評価を再現できること、誤選択を含む独立正解の試験で集計を検証すること、既存Unityテストが通ること。選択CPU時間はウォームアップ後に測り、DSP・通信時間と混同しない。

その後は、8工程のローカル操作シーンと作業イベント接続、3人のVR協調操作、Photon / Voice同期、Quest実機の音声・聴取試験、比較実験と論文の順で進めます。

## 既知の制約・次回見直す点

- 8工程の具体的な構成、担当A/B/C、重要度閾値0.6、強調倍率1.5、完了済み工程の扱いは初期実装上の仮定です。研究計画で確定した条件とは区別します。
- Proposedは状態変化があるとき、到達可能な後続工程の担当者を選びます。通常は完了済み工程を除外し、Blocked化またはCompletedからの差し戻しなら含めます。前提条件別の詳細な影響伝播は未実装です。
- 現Proposedは対象工程自体の担当者を選ばず、状態変化なしの要求・警告も選びません。意図ラベルは保持のみです。見逃し事例を評価データに含め、必要ならルールを改良します。
- DependencyModelの工程配列・各工程は可変です。現状はメインスレッドで扱い、評価器には状態を使い回さない独立スナップショットを用意します。
- Submitは変化前状態と現モデルの一致を要求します。状態を先にSetProcessStateした後で同じ変化をSubmitすると拒否されます。イベント経路を一本化してください。
- 発話中の再判定では保存された発話の変化ラベルと最新工程状態を併用します。後のイベントで変化が解消した場合の有効期間・失効規則は未設計です。
- 発話IDはアクティブ集合のキーです。重複IDの扱い・ラベルの不変性・参加者や音源の入力検証は今後強化できます。
- 新Tokenは空間観測を内包しますが、自動収集や新形式のSerializer / Transport / CSVには未接続です。
- 強調はAudioSource.volumeを直接変更し、上限は1です。元音量1では強調差が出ません。平滑化・聴取確認・複数コンポーネントによる音源所有権の検証は未実装です。旧Renderer等との二重制御を避けます。
- LatestRecipientsは全アクティブ発話の集合和です。発話単位の評価にはSelectの結果を使います。LatestSelectionMsには選択と音量適用予約が含まれ、Select単体の時間とは異なります。
- 既存AdaptiveAudioTest等のシーンは旧3方式です。新5方式や組み立て操作がシーンで動くと誤認しないでください。
- Photon / Voice / Meta XR Audioは未導入。Questでの動作・聴取、参加者実験、聞き逃し減少の実証は未実施です。

## 次回への依頼文

「C:\Users\acd-pc67\vr-scene-token-audio のAGENTS.mdとdocs/handoff.mdの最新チェックポイントを読み、Gitの状態を確認してください。まずUnityのLocalResearchPreviewで画面・確認音の予備検証を行い、独立ラベルと既知の不要警告・見逃しを確認する段階から再開してください。」

## 2026-10-27 最新計画への更新（この節を優先）

ユーザーの最新計画は通常時の関連度＋AIと緊急時の直接警告です。詳細は `rotor-warning-scenario.md`。既存5方式と未コミット変更は保持しました。今回 `EmergencyWarningPolicy` と警告DTO、6件のEditModeテストを追加。球内・境界侵入と一定相対速度による先読みをAIなしで判定します。Unityアセットの.metaも作成済みです。

Unity 6000.0.58f2でEditMode 35/35、PlayMode 4/4 Passed。結果XMLを確認しました。最初のサンドボックス内実行はライセンス取得で停止し、通常環境の再実行が成功しました。研究効果やネットワーク遅延の実証ではありません。

次は独立ラベル付き軌跡の決定的な再生とCSV計測。既存5方式のCSV実行器も未完成です。通常時AI・配信4方式・緊急警告の送信/音声・VRシーン接続・実機検証は未実施。連続警告の抑制、失効・再送、追跡欠損時の方針も未定です。ローカル変更のみでcommit/pushしていません。
## 2026-10-27 ローカル再生評価・プレビュー（再開時はこの節を優先）

前節の次作業だった再生評価・CSVを実装・実行しました。入口は docs/local-replay.md。LocalReplayEvaluation、EditorのLocalReplayRunner、Tools/Run-LocalReplay.ps1、docs/fixturesの2 JSONを追加。警告13観測×2条件=26行、受信者8場面×5方式×2人=80行、方式別集計、実行時の入力コピーをSceneTokenLogs/local-replayへ出力。入力検証は書き込み前に行い、更新後工程を方式ごとに独立コピーします。正解ラベルはアルゴリズムから生成せず手作成ですが、第三者による検証は未実施です。

警告PredictiveDirectはTP6/FP1/FN0。引き返し場面の誤警告を残しています。既存ProposedはTP7/FP0/FN2。同工程要求と変化なし警告の見逃しを残しています。これは合成入力の回帰確認で、研究効果の実証ではありません。警告条件ごとに正解の定義が異なるためRecallを直接比較しません。CPU時間のみ測定し、送受信・音声開始・実際の期限達成率は未測定です。

LocalResearchPreviewと生成メニューを追加し、Assets/Scenes/LocalResearchPreview.unityをバッチ生成済み。Unityで開いてPlayするとサンプル切替、危険球と対象者、独立正解、5方式の選択を確認できます。合成確認音は初期オフ。記録サンプルを1秒ごとに表示する機能であり、実時間軌跡・物理・多人数VRの再生ではありません。画面描画と実音の人による確認は未実施。Build Settingsの既存一覧は変更していません。

最新UnityテストはEditMode 40/40、PlayMode 5/5 Passed（両XML確認）。CSV出力バッチも終了コード0。既存変更を保持し、commit/pushしていません。

次の作業：通常時4方式の入出力契約と状態変化なしの必要発話条件を具体化。緊急警告の有効期間・再警告・追跡欠損時の扱いを決め、ローカル音声提示時刻を計測。その後、実際の作業シーン、AI、Photon、実機へ接続。独立ラベルの第三者検証と実験設計も残っています。

## 保存チェックポイント：2026-10-27（再開時の入口）

ユーザーの依頼により実装作業をここで区切り、研究資料・実装・テスト・プレビューシーン・合成入力をローカルGitにまとめて保存します。以前の節にある「未コミット」の記述は当時の履歴です。保存コミットは `git log -1 --oneline` で確認してください。GitHubへのpushは今回行いません。

次回は追加実装より先に、ローカルでの予備検証から始めます。

1. Unity 6000.0.58f2でAssets/Scenes/LocalResearchPreview.unityを開きPlay。
2. 場面切替、先読み有無、対象者の位置と危険球、合成確認音を人が確認し、docs/validation.mdへ結果を記録。
3. 工程表・安全条件から独立正解を見直す。実装者の合成ラベルは第三者未検証。
4. 既知の不要警告1件（turn-away）と既存Proposedの見逃し2件（same-process-request / unchanged-safety-warning）の妥当性と改善方針を検討。
5. その後、通常時4方式の契約、AI、警告の有効期間・再警告、音声開始計測、作業シーン・Photonの順に進める。

直近の検証：EditMode 40/40、PlayMode 5/5 Passed。今回は文書と保存のみなのでUnityテストは再実行しません。CSVは警告26行・受信者80行。CPU時間は提示遅延ではなく、研究効果・実機安全性能は未実証です。

生成済みCSVはSceneTokenLogs/local-replay、テストXMLはLogsにローカル保存されています。これらはGit管理外です。入力JSON・実行スクリプト・検証記録はGitに保存するため、別環境でも再生成できます。具体的なコマンドと操作はdocs/local-replay.md。別PCへ移す場合は、このローカルコミットをpushするかGit履歴を含むバックアップを取ってください。