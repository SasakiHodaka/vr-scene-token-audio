# 2026-11-12 構成変更と一次調査

今回のユーザー指定を優先し、主題を対話中心のScene Tokenの構成・評価、利用場面をQuest 3初心者1人＋PC熟練者1人、基盤を既存ドローン組立シーンとする。習熟度別支援は応用機能。詳細・調査根拠・次の手順は [dialogue-scene-token-plan.md](dialogue-scene-token-plan.md)。調査用ソースでは生成・工程進捗にFusion依存があるため単純削除しない。実行中プロジェクトとの一致、セッション不一致と描画異常の原因は未確認。今回の変更は文書のみ、テスト再実行なし。コード・シーン変更、実機検証、commit/pushは行っていない。既存試作は保持する。

# 2026-11-12 収録データ解析と探索遅延修正（最新）

ユーザー報告の数秒の遅延に対し、実行中のUnityはDownloads/fusion-vr-training-2.0.6、Drone Training Captureシーンと特定。最新収録24件の元観測・CSV・フレームに欠番やイベント欠落なし。初期状態17件、実操作・工程変化7件。生成後は4.73 FPS、CPUカウンタ中央値208.47 ms。Binderの全Component×部品×親探索を独立51部品テストで再現し、探索中央値182.55→0.6564 msへ修正。型・メンバーのキャッシュ、Console詳細診断の任意化、探索時間の性能CSV追加も実施。実際のFusionプロジェクトの既存モジュールを更新済み。SDKと元シーンは保持。

詳細・記録先・制約は [latency-analysis-2026-11-12.md](latency-analysis-2026-11-12.md)。このリポジトリには解析器・集計・修正パッチ・分離検証スクリプトを保存。実行中プロジェクトを閉じず、分離UnityプロジェクトでPlayMode16/16・EditMode2/2、XML確認済み。独立テストの高速化を実機FPSの改善と混同しない。次は再コンパイル後の同シーンをQuestで再生し、操作ログ維持・FPS・追加したBinder探索時間を確認する。対話情報は今回の24件に含まれず、発話解析・研究効果は未検証。既存の未コミット文書を保持し、commit/pushは行っていない。

# 2026-11-12 実ログのScene Token処理

Scene Token研究の正本は `C:\Users\acd-pc67\scene-token-papers` と判明し、同リポジトリのAGENTS/既存生成・復元・比較器を利用した。Tools/process_assembly_tokens.pyを追加、実収録24フレーム72関係から共通9項目を24/24一致で復元。初期状態17・その後の操作/工程変化7。発話未収録のため対話条件や支援候補は作成していない。工程進捗・姿勢等は現Token対象外と明記。同情報比較ではイベント10,082 bytes、明示関係23,571 bytesで優位性なし。Python72/72成功。結果・元証跡・Token・復元は研究正本のLogs/assembly-token-replay-20261112-130708-v1、説明はdocs/assembly-token-replay-20261112.md。今回C#/Unity変更なし。研究側旧Runtimeの再導入で、前節の実操作側遅延修正を上書きしないこと。両リポジトリとも今回commit/pushなし。

# 2026-11-12 現状保存（最新）

ユーザーの保存依頼により、本リポジトリの遅延解析・修正差分・検証手順・研究引き継ぎと、研究正本scene-token-papersのToken処理を別々にローカルコミット保存する。GitHub pushなし。実操作側102ファイルに加え、採用Token出力・元収録・対応性能ログ・Passed XML等を `C:\Users\acd-pc67\SceneTokenBackups\20261112-145414-ab8ca4ee` へ保存し、コピーのハッシュを確認済み。コミット後のGit bundleも同所へ保存。研究正本のdocs/progress-checkpoint-20261112.mdを次回入口とする。次は保持対象の不足整理とQuestでの遅延対策後の確認。保存時のテスト再実行なし、既存のPython72/72・分離Unity2/2と16/16の結果を保持する。

# 作業引き継ぎ

## 2026-10-28 保存チェックポイント（最新の再開点）

ユーザーの「進捗を保存しましょう」により、P0〜P3、P4アダプタ雛形、テスト、研究文書と入力JSONをローカルGitにコミットして保存する。以前の「明示承認までcommitしない」は今回の保存依頼により承認済み。GitHubへのpushは行わない。保存コミットは `git log -1 --oneline` で確認する。

ユーザー向けの報告をdocs/progress-report.mdに保存。報告では場面IDだけを使わず、8場面すべての入力と2方式の実行結果を説明する。問題点は「これから取り組むこと」にまとめ、自動テストの節はユーザー向け報告には載せない。技術的な結果・制約・テストはvalidation.mdとcommunication-comparison.mdで維持する。

再開時はこの節とP1〜P3の実装節を読み、Git状態を再確認する。複数音声の重なりは既存の発話別管理・音源別強調を再利用できるが、新選択器と重畳音声シーン・聴取評価の接続は未実装。次の開発候補は録音音声2本を重ねるローカルシーン、新選択器との接続、AI実接続、警告制御。Photon・Quest統合と研究効果は未検証。正解・元入力・既知の失敗例を保持する。

直近の検証済み状態はPython 31/31、Unity EditMode 54/54・PlayMode 6/6。今回の保存準備は文書のみなので再実行しない。CSV・テストXMLはローカルのSceneTokenLogs・Logsに保持するが、Gitには含めない。別環境では保存した入力と実行スクリプトから再生成する。

## 2026-10-28 P1〜P3実装・比較実行、P4雛形（最新・この方針を優先）

ユーザーが設計の細部確定より既存コードを活用した実装と動作検証を優先する方針へ変更。P1〜P3をまとめて実装し、P4は外部AIなしのアダプタ雛形まで進めました。以前の「Phase 2確定前に追加実装しない」は今回のユーザー指示で更新されています。commit/pushは禁止のままで、今回も実行していません。

実装：CommunicationPipeline.cs（共通入出力・分離インターフェース・入力隔離）、RuleSpeechInterpreter.cs（限定語句・文脈ルール、既存Proposedを使う選択器、未接続AIアダプタ）、CommunicationComparison.cs（依存関係あり／なし、指標・N/A・開発／本評価の区別）、Tools/export_comparison.py（P0→C#変換）、EditorのCommunicationComparisonRunner、Tools/Run-CommunicationComparison.ps1。Unityアセットの.metaも追加。実行方法・仕様・制約はdocs/communication-comparison.md。

正解・元JSON・P0 JSONは変更せず、AIが推論したという出力も生成していません。比較は通常時S01〜S08の開発8場面、16判断、受信者32行。候補正解を持つ7場面を集計し、S08は判断のみ。研究用は未承認のため0件、全指標N/A。S09〜S12はP5のためスキップ理由を記録。依存なしTP5/FP0/FN1、ありTP5/FP1/FN1は開発試験値で、研究効果ではありません。

S01の余分なCと、S07の入力本文不一致による見逃しを保持。S07の既存JSONはtrigger本文が直前の文脈発話と同じで、設計文書の要求文と異なります。データを修正せずexport-info.jsonへ繰り返し発話の確認事項を出力。文書の要求文を使った独立単体試験はBを選びます。このFNを意味理解の性能とは扱いません。

検証：Python 31/31、Unity EditMode 54/54、PlayMode 6/6成功、両結果XMLを確認。既存FP1/FN2回帰も成功。比較バッチ終了コード0、CSV行数とN/Aを確認。初回Unityは制限環境のライセンスエラー後に通常環境で実行。新処理のJSONコピーで省略値が空文字になる不具合をテストで発見し修正、再実行で全件成功。

次はP4のバックエンド実接続（待機上限・非同期・出力検証）、その後P5の警告期限・重複抑制・再警告。S07の正式なデータ修正・候補正解の承認は別途根拠を確認して行う。空間観測は接続口のみ、既存JSONから実測値を作らない。P6の既存Photon環境への統合、Quest実機検証、研究効果の実証は未実施。ローカル実装・VR統合・実機検証・効果実証を分けて記録する。

## 2026-10-28 P0実装・検証（最新の再開点）

ユーザーの依頼に基づき既存C#を調査し、12場面のdocs/fixtures/scenario-design-v0.1.json、Python検証器Tools/validate_scenarios.py、自動テストTools/tests/test_validate_scenarios.pyを追加。既存の工程・選択・警告・CSVと既知FP1/FN2回帰は維持。仕様・実行手順・既存コードとの分担はdocs/scenario-validation.md。

検証結果はERROR 0、WARNING 31、構造PASS 12、評価対象0件（全場面draft）。確認前の正解・期限を確定扱いしない。S05の安全確認無効化は暫定設計。S08の情報不足とS11の未来軌跡ラベルは二値受信者評価から除外する。出力は確認済み設計形式であり、Unity形式への変換はP1以降。元JSONを書き換えない。

Python 23/23成功、Unity EditMode 40/40・PlayMode 5/5成功（2026-10-28の両XML確認）。Unityは制限環境のライセンス取得エラー後、承認された通常環境で再実行。詳細はvalidation.md。

次はレポートを使って人による根拠・工程・期限のレビューを進める。承認を記入するだけで独立確認を実施したことにはしない。P1共通入力、発話解釈と選択の分離、P3以降の比較・AI・警告制御・VR統合は未実装。今回commit/pushは行っていない。ローカル実装と、VRシーンへの統合・Quest実機検証・研究効果の実証を分けて管理する。

## 2026-10-28 12場面の分類・設計レビュー（最新）

ユーザー指定の最優先作業としてscenario-design.mdに全12場面の分類・行動根拠・未解決点を追記。S01〜S06は構造化情報からルールで判断可能、S07は文脈意味理解の検証候補、S08は情報不足のため判断保留、S09〜S12は緊急判定とその対照。AI必須と実証済みの場面はない。

S01/S05は明示依頼により依存グラフなしでも解ける可能性、S06は担当更新の効果、S07は文脈ルールでも解ける可能性を明記。暗黙の支援要求はまだ場面化されていない。次は依頼先を明示しない対照、文脈を変えた対照、情報不足の採点を詰め、独立レビュー・期限設定・文献比較を行う。Phase 2と正解ラベルは未確定。元データ・失敗例は保持し、今回は文書のみ。commit/pushは行っていない。

## 2026-10-28 シナリオ設計の着手・保存状態

ユーザーがPhase 1〜4、Phase 2の新規性・AIの役割・要素を分離する比較の優先を再確認。進捗を「ローカル実装」「VRシーンへの統合」「Quest実機検証」「研究効果の実証」に分ける。次の成果物としてscenario-design.mdに12場面の設計初稿v0.1を作成。発話・必要行動・受信者候補・相対期限・正解根拠と確定待ち事項を記載。既存JSON・失敗例・判定器は変更しない。

次は同表の工程整合性、受信者の根拠、期限、曖昧発話の採点を確認し、第三者レビュー後に版を固定する。新規性・AI優位性は未検証。追加実装より研究設計を優先する。

編集前のGit確認では最新コミットはb37dc60、mainはローカルのorigin/main追跡参照より1コミット先。今回の文書は作業ツリー上にあり未コミット。今回commit/pushは行っていない。リモートをfetchしていないため、現在のGitHub側の先端は未照合。

## 2026-10-28 ユーザー指定の研究優先順位（以後はこちらを優先）

テーマを維持し、Phase 1：既存実装と評価データの検証 → Phase 2：提案手法・比較条件の確定 → Phase 3：VR統合 → Phase 4：比較実験とする。追加実装より、新規性・AIの必要性・評価の妥当性を優先。工程依存関係とAIの貢献を分離する比較を設計する。具体案と完了条件はresearch-overview.mdに追記済み。

次はプレビュー確認記録、工程状態・正解ラベルの根拠、必要発話の本文と行動を整理する。元入力と既知の失敗を保持し、ラベルを判定出力に合わせない。Phase 2の仕様確定前にAI・通信等の追加実装を進めない。既存別プロジェクトのPhoton基盤と本リポジトリへの未統合を区別する。今回の更新は文書のみで、新たな実装・実験・文献調査は行っていない。

2026-10-28：ユーザーの依頼により、これまでの研究と今後の作業を [research-overview.md](research-overview.md) に整理しました。旧3方式・旧5方式・最新4方式、実装と効果実証を区別し、次に決める問いと作業案の完了条件を記載。新たな実装・実験・文献調査は行っていません。

## 2026-10-28 再開・予備確認（最新）

ローカルmainは保存コミットb37dc60、origin/mainより1コミット先で、再開時の作業ツリーはクリーン。今回pushしていません。ローカル再生を再実行し、Unityログ終了コード0、警告26行・受信者80行、既知のFP1/FN2を再確認しました。詳細はvalidation.md。

追加実装前の予備検証として、local-replay.mdに画面・確認音のチェックリストと3事例のレビューを追記しました。turn-awayとapproachに同一観測があり現入力からは区別不能、必要発話の本文が未収録、工程スナップショットには実際の工程進行と整合しない合成状態がある点を明記。既存入力・正解・アルゴリズムは保持しました。

次は同チェックリストで人による表示・聴取確認を行い結果をvalidation.mdへ記録し、要求・警告の具体的な内容と必要な行動を独立に定義します。その後に通常時4方式の契約と警告の有効期間等を設計します。今回の変更は文書のみでテスト再実行不要。人による確認・第三者ラベル検証・実機検証は未実施です。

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
