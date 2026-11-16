# 実装・検証結果

## 2026-10-28 P1〜P3・P4雛形

ユーザーの最新指示により実装と動作検証を優先。共通入力・出力、発話解釈と受信者選択の分離、依存関係切替比較、P0→C#変換、AI未接続アダプタを追加しました。[仕様・実行方法・開発結果](communication-comparison.md)。既存C#と評価JSON、P0の12場面JSONは変更していません。

|検証|結果|
|---|---|
|Python 3.14.5 `python -m unittest discover -s Tools/tests -v`|31/31成功|
|Unity 6000.0.58f2 EditMode|54/54 Passed、failed=0を結果XMLで確認|
|Unity PlayMode|6/6 Passed、failed=0を結果XMLで確認|
|比較実行 `Tools/Run-CommunicationComparison.ps1`|終了コード0、開発8場面×2方式＝16判断・受信者32行、研究用0場面・全指標N/A|
|既存互換性|旧5方式・警告・CSVの試験が成功、不要警告1件と見逃し2件の回帰・元データ内容固定を維持|
|AI雛形|未接続・失敗はUnavailable。オフラインバックエンドの接続試験はactualAiInference=false|

Pythonでは観測と正解の分離、将来イベントの非混入、担当・状態更新一回、未承認を研究用へ出力しないことも検証。C#ではモード切替による選択差、明示要求、文脈、確認要求、担当変更、差し戻し、入力変更の隔離、独立正解に対する誤り集計、N/A、未承認除外、CSV文化設定を検証しました。

最初の制限環境のUnity実行はライセンス取得エラー。通常環境の初回EditModeで新規テスト9件が失敗し、JSONコピーで省略文字列が空文字となり選択器がNullReferenceExceptionになる原因を修正。再実行したEditMode / PlayModeの全件成功を確認しました。

開発結果は依存なしTP5/FP0/FN1、ありTP5/FP1/FN1。S01の過剰選択とS07の既存JSON本文の不一致を保持し、export-info.jsonと仕様書に記録しました。未承認の候補正解による動作検証であり、研究効果・AI性能の実証ではありません。計測はCPU時間のみ。VRシーン接続・音声提示遅延・Quest・Photon・参加者実験は未検証です。

## 2026-10-28 P0 シナリオJSON・Python検証器

既存C#の工程モデル・受信者選択・警告判定・CSV検証・失敗例回帰を調査し、変更せず維持。12場面の設計JSON、Tools/validate_scenarios.py、Tools/tests/test_validate_scenarios.pyを追加しました。手順・検証範囲はscenario-validation.md。

- Python 3.14.5、`python -m unittest discover -s Tools/tests -v`：23/23成功。参照・循環、前提工程、差し戻し、時刻、期限参照、必要行動・根拠、承認状態、未確定・将来軌跡ラベルの除外、入力非変更、CLIの入力上書き拒否、不正JSON、既存入力の内容固定を確認。
- 12場面の実行結果：ERROR 0、WARNING 31、構造PASS 12、評価対象0。全場面draftを維持。確認済みという意味ではありません。結果はSceneTokenLogs/scenario-validation/report.json、確認済み設計データの出力はeligible.json（現在0件）。生成物はGit対象外。
- Unity 6000.0.58f2、Tools/Run-UnityTests.ps1：EditMode 40/40、PlayMode 5/5成功。2026-10-28の両結果XMLでPassed・failed=0を確認。既知の不要警告1件・見逃し2件を含むC#回帰は維持されています。
- 制限環境の初回Unity実行はライセンス取得エラー（終了コード198）。承認された通常環境での再実行が成功しました。

Unity/C#や既存評価JSONは変更していません。新JSONは設計検証用の別形式で、既存Unity評価器への変換は未実装。人によるレビュー、期限・正解の確定、表示・聴取確認、VR統合、Quest実機検証、研究効果の実証は今回行っていません。

## 2026-10-28 再開時の予備確認

保存コミット `b37dc60` と変更のない作業ツリーから再開。`Tools/Run-LocalReplay.ps1` を実行し、Unityログの終了コード0、警告CSV26行・受信者CSV80行を確認しました。ReactiveDirect TP4/FP0/FN0、PredictiveDirect TP6/FP1/FN0、旧Proposed TP7/FP0/FN2で、前回の回帰値と一致しました。

入力とプレビューコードを照合し、`docs/local-replay.md` に目視・聴取用チェックリストと3失敗例の分析を追記。turn-awayの初期観測がapproachの途中観測と同一であること、必要発話の本文が未収録であること、工程スナップショットが実行可能な工程進行を保証しないことを記録しました。ラベル・選択ルール・コードは変更していません。

人による画面・実音確認と第三者ラベル確認は引き続き未実施。今回は文書のみの変更のためUnityテストは再実行していません。直近のテスト結果は2026-10-27のEditMode 40/40、PlayMode 5/5です。

## 研究計画変更後の検証（2026-10-21）

Unity 6000.0.58f2、Windows Editor、batchmode / nographicsで`Tools/Run-UnityTests.ps1`を実行しました。結果XMLは`Logs/editmode-results.xml`と`Logs/playmode-results.xml`です（生成物のためGit対象外）。

|検証|結果|
|---|---|
|EditMode|29 / 29 Passed|
|PlayMode|4 / 4 Passed|

追加した試験で5方式の選択集合、状態変化なしの抑制、完了済み工程の除外と異常時の再選択、担当変更、話者除外、循環・未知工程参照・不正重要度の拒否、独立正解に対する指標集計を確認しました。

PlayModeでは2話者の同時発話に対する音源別強調、重複倍率の抑制、発話終了と担当変更に伴う音量復元、方式切替、無効化時の復元、空間音声設定の保持、古い状態変化ラベルの拒否を確認しました。

これらはローカルのアルゴリズム・音量制御の検証です。3人のVR組み立て、ネットワーク音声、Quest聴取、正解ラベル付き比較実験、聞き取り改善の実証は未実施です。詳細な範囲は[実装計画](implementation-plan.md)を参照してください。

以下は旧3方式の試作の検証記録です。

実施日: 2026-10-20。Unity 6000.0.58f2、Windows Editor、batchmode / nographics。

## 結果

|検証|結果|証拠|
|---|---|---|
|パッケージ復元・Unityコンパイル|成功|Logs/bootstrap.log、Logs/quest-setup.log、最終テスト実行でもコンパイル成功|
|4シーン生成|成功|Assets/Scenes/*.unityとmetaを管理。NetworkAudioTestは無効の足場としてBuild Settingsに登録|
|Quest向けOpenXR設定生成|成功|Android OpenXRLoader、Meta Quest / Touch / Touch Plus features、ARM64 / IL2CPP、Input System設定を生成|
|EditMode|**24件成功、失敗0、skip0**|Logs/editmode-results.xml|
|PlayMode|**3件成功、失敗0、skip0**|Logs/playmode-results.xml|
|秘密情報の簡易検査|該当なし|新規Assets / Packages / ProjectSettingsにApp ID設定・APIキー形式・秘密鍵ヘッダーを検出せず。完全な秘密検出の保証ではない|
|Quest 3の表示・入力・聴取|未実施|接続実機による試験が必要|
|Android APKビルド|未実施|AndroidターゲットのValidationと端末検証が必要|
|Photon二者接続・Voice・協調作業|未実施・新規プロジェクトでは未導入|Phase 5は設計のみ|
|Meta XR Audio / HRTF|未導入・未検証|標準Unity 3D AudioSourceでローカル検証|

Unityの初回通常実行ではサンドボックス側のライセンス認識が失敗した。上記のテスト結果はユーザー環境のライセンスで実行し、XMLのPassedと件数を確認したもの。プロセス起動コマンドの終了だけを成功判定にしていない。
Logsは生成物としてGit対象外。再現手順はTools/Run-UnityTests.ps1、またはUnity Test Runnerを使用する。

## テストで確認した内容

- Baselineの無遮蔽/半遮蔽/全遮蔽のgain・LPF、Always Clearの固定軽減、Adaptiveの通常/重要指示/期限/作業段階/緊急。
- 全方式で方向と基本距離モデルを変更しないこと、未取得遮蔽の保守的フォールバック。
- 障害物の移動、聞き手が壁内部にある場合、回転/スケールに依存しない聞き手座標、同位置・ほぼ同位置の方向。
- JSON往復、ローカルTransportの一回配送、無効JSON/非有限値の拒否、文化設定に依存しないCSVとID引用符。
- PlayModeでvolume/LPFを平滑化し、pitch/spatialBlendを変えず、無効化時に元volume・既存LPFのcutoff/enabledを復元すること。
- managerからRendererへ制御値を適用してCSVへ出力し、制御停止時に設定を復元すること。
- 実際のAdaptiveAudioTestシーンをロードし、壁ありBaseline→Always Clear→緊急Adaptive→壁移動→音源移動→source登録解除→停止を実行。遮蔽・方向・制御値・CSV・解除時復元を確認した。

## 完了条件の判定

1. 空間/作業情報のToken化: ローカルテストで確認。VR頭部入力用接続と最小ローカルリグは実装、実機では未確認。
2. TokenのCSV確認: 自動試験で確認。
3. 3方式切替: ポリシー試験とシーン結合試験で確認。
4. 障害物/重要度反映: 自動試験で確認。
5. 既存VR/Photon維持: 元プロジェクトを変更していない。新規プロジェクトへの移植・維持の実証は未達。
6. テスト/制約文書化: 本書とarchitecture、migration、implementation-planに記録。

Phase 1〜4のローカルモジュール実装とEditor自動検証は実施済み。Quest聴取、既存VR/Photonとの回帰、音響SDKの統合を含む全完了条件が達成済みとは扱わない。

## 制約

遮蔽は直接経路の二値コライダー判定。回折・透過・材質・周波数別伝搬・実測遮音量は扱わない。20Hzの実時間間隔はフレーム/負荷に依存し、正確なハードリアルタイム制御ではない。
Rendererの平滑化はフレーム更新であり、DSPサンプル精度の無クリックを実測保証していない。nographicsでの試験は聴取や空間定位の検証にはならない。
音源volume/LPFを同時に別スクリプトが更新する構成は非対応。元の有効LPFより高いカットオフにはしないため、既存LPFがある環境ではAlways Clear/Adaptiveの実効効果が制約される。
LocalXRTestRigは最小の移動/追跡/ボタン入力であり、Fusion協調操作リグや物体把持の代替ではない。画面用UIはVR用UIとして設計していない。
処理時間はポリシー/収集/適用予約のCPU時間で、DSP・ログI/O・ネットワーク遅延を含まない。STI/SNR/定位/理解度・作業効率の改善は未評価。

## 2026-10-27 緊急警告判定

Unity 6000.0.58f2、Tools/Run-UnityTests.ps1を通常環境で実行。EditMode 35/35、PlayMode 4/4 Passed、両結果XMLのPassedを確認。追加6件は停止時、球内・境界、予測時間の内外、静止・離反・非交差、接線、不正入力を検証。最初の制限環境での実行はライセンス取得エラーとなり再実行。ネットワークと音声提示は未接続で、通信遅延・警告性能の研究評価は未実施。
## 2026-10-27 再生評価・ローカルプレビュー

Tools/Run-LocalReplay.ps1 -CreatePreviewをUnity 6000.0.58f2で実行、終了コード0。警告26行・受信者80行と方式別集計、入力コピー、説明ファイルを生成。LocalResearchPreview.unityと.metaを生成。EditMode 40/40、PlayMode 5/5 Passed。警告の既知FP、既存Proposedの既知FN、入力不変性、更新後状態の検証、CSVエスケープと小数点ロケール、不正・重複・時系列入力拒否、プレビューの位置・判定切替を検証。画面表示・実音の人による確認、通信・提示遅延、参加者実験は未実施です。

## 2026-11-16 初心者支援ローカル経路

Unity 6000.0.58f2、Tools/Run-UnityTests.ps1の最終結果はEditMode 58/58・PlayMode 9/9 Passed。両結果XMLを確認。前提工程拒否、再送冪等性、コピー隔離、未確認／競合知識、習熟度別見守り、履歴ベース引継ぎと64件上限、非協力バックエンドの期限と増殖防止、工程変更の音声取消・古い認識結果拒否を検証。人による聴取・理解、実サービス接続、Photon同期、Quest実機遅延、学習効果は未検証。詳細はlow-latency-assistance.md。

## 2026-11-16 支援履歴と適応の検証

最終Python 39/39、Unity EditMode 63/63・PlayMode 11/11 Passed。Tools/Run-UnityTests.ps1でLogs/editmode-results.xml・Logs/playmode-results.xmlを確認。前回63/63・10/10後、方針レビュー／ロールバック、Token形式別履歴、評価前の凍結、元ログ上書き防止を含む最終コードで再検証した。

新規試験は学習用／評価用・実／合成・初心者の分離、支援付き成功と自立成功の区別、明示質問や前提工程の維持、JSONLの再読込とコピー隔離・重複・破損・書込失敗、過去の失敗による次回の支援変更、レビューなし更新拒否とロールバック、未判定・未完了・比較対象欠損の集計、未来の履歴／評価データ混入拒否、不正な数値を扱う。実作業効果・人の上達・ランダム割付・実機遅延の実証ではない。手順と制約はsupport-learning.md。
