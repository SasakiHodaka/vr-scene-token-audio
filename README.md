# vr-scene-token-audio

VR遠隔協調作業において、作業状態の変化と工程間の依存関係をScene Tokenで表し、必要な作業者へ選択的に音声を強調する研究用Unityプロジェクトです。

2026-10-27：[最新研究方針と危険接近シナリオ](docs/rotor-warning-scenario.md)に基づき、通常時の関連度＋AIと緊急時の直接警告へ拡張します。危険領域への侵入・接近を判定する `EmergencyWarningPolicy` を追加しました。AI・通信・警告音声提示は未接続です。

## 研究の中心

参考文献は[支援学習とScene Tokenの論文一覧](docs/references-support-learning.md)を参照してください。

2026-11-16追記：[支援結果から次回支援を調整する循環](docs/support-learning.md)を追加。Scene Tokenに対応付けた永続履歴、明示的な結果評価、ルールによる履歴適応、固定方式との比較器、版付き方針の更新／ロールバックAPIを用意しました。機械学習モデル・強化学習・実初心者への改善効果は未実装／未検証です。

作業を再開する場合は[引き継ぎ・次の実装手順](docs/handoff.md)から確認してください。

距離・方向だけでは、離れた後続工程の担当者に必要な発話を判断できません。発話対象工程の状態変化を依存グラフ上で追跡し、影響する工程の担当者を選択します。その他の作業者には通常の空間音声を提示します。

- [研究計画書](docs/research-plan.md)：背景・目的・手法・実験・評価・予定。
- [これまでのおさらいと今後の作業](docs/research-overview.md)：最新方針、現在地、残る研究課題、作業の優先順。
- [進捗報告](docs/progress-report.md)：実装済みの内容、8場面の実行結果、これから取り組むこと。
- [研究仕様と操作方法](docs/dependency-audio.md)：8工程、5方式、初期ルール、Unity接続。
- [比較実験計画](docs/experiment-plan.md)：正解ラベル、シナリオ、指標。
- [実装計画](docs/implementation-plan.md)：実装範囲と残作業。
- [検証記録](docs/validation.md)。
- [シナリオJSONの品質検証](docs/scenario-validation.md)：12場面の参照・工程順序・時刻・根拠・確認状態をPythonで検査。
- [共通処理と依存関係の比較](docs/communication-comparison.md)：P1〜P3の実行、開発／本評価の分離、P4の未接続AIアダプタ。

## 開発環境・実行

ローカルでの最初の確認は[再生評価・プレビューの手順](docs/local-replay.md)を参照してください。`Assets/Scenes/LocalResearchPreview.unity` で警告の先読みと既存5方式を確認でき、`Tools/Run-LocalReplay.ps1` で比較CSVを生成できます。

Unity **6000.0.58f2**、OpenXR 1.15.1、Unity Test Framework 1.5.1。対象はMeta Quest 3。Photon Fusion / Voice、Meta XR Audioは未導入です。

1. Unity Hubでプロジェクトを開きます。
2. 新しい受信者選択を組み込む場合は、聞き手ごとにDependencyAudioExperimentを追加し、listenerIdと発話者別のローカル再生用routesを設定します。[接続方法](docs/dependency-audio.md)を参照してください。
3. Window > General > Test RunnerからEditMode / PlayModeを実行します。コマンド実行はTools/Run-UnityTests.ps1です。

Assets/Scenes/AdaptiveAudioTest.unityは旧音響試作です。距離・遮蔽・重要度・期限に基づくBaseline / Always Clear / Adaptiveの3方式を確認できます。今回の5方式比較や3人のドローン組み立て環境はこのシーンには未接続です。

## 現在の範囲

実装：ラベル付きScene Token、3人・8工程の依存グラフ、5方式の受信者選択、状態・担当変更時の再判定、同時発話の音源別強調、Precision / Recall / F1・不要強調率の集計。危険球の侵入・接近予測、合成データの再生比較とCSV出力、デスクトップ用プレビューも追加しました。

未実施：3人で実際に組み立てるVRタスクシーン、ネットワーク同期、発話認識、通常時AI、配信4方式の比較、参加者実験、Questでの聴取実験。音声強調の実装や合成データの再生だけでは聞き逃しの減少を実証できません。

旧試作の設計は[architecture](docs/architecture.md)、移植情報は[migration](docs/migration.md)、通信設計の参考は[photon-integration](docs/photon-integration.md)に残しています。

2026-11-16：[初心者VR・熟練者PCの低遅延支援と操作マニュアル](docs/low-latency-assistance.md)。工程・履歴、根拠付き知識、習熟度別判断、字幕・期限付き録音をローカル接続。UnityのScene Token Audio > Create Training Support Previewから確認できます。画像・ASR・TTS・外部AI・Photon・Quest実機は未接続／未検証です。
