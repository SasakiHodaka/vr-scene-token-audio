# vr-scene-token-audio

[現在の研究状況と検証範囲](docs/current-research-status.md)

研究資料の入口は [Scene Tokenの研究枠組みと基本資料索引](docs/research-framework.md) です。要求条件から設計、評価、改善記録までたどれます。

改善サイクル1の記録は [構成図・データフロー・対話図と再実行結果](docs/current-system-cycle-1.md)。個別の検証には [改善サイクル評価票](docs/cycle-evaluation-template.md) を使います。

研究テーマは「VR遠隔協調作業(意味的空間音声・通信手法)のためのScene Tokenの構成」です。研究の中心はScene Token自体の設計・情報構成・妥当性検証であり、音声強調・受信者選択・支援調整は応用機能です。

次回の再開は [進捗・再開メモ](docs/RESUME.md) から。完了済み・採用データ・次の作業・実行手順・バックアップ復元方法をまとめています。

最新接続：[Unity観測→Token→復元→既存音声制御](docs/unity-observation-integration.md)。既存ドローン取得へ操作/位置/工程と明示関係のレコーダーを導入。新規Unity自動取得と過去のcallbackを処理し、F/W/Rと独立関係からの音声ビュー接続を検証。Python155/155、研究Unity69/69・19/19、分離取得2/2・17/17成功。新規の人VR協調作業収録は未実施で、実操作手順と正解資料の準備が次の作業です。

最新比較：[同一品質の重複削減・処理費用・欠落条件](docs/relation-efficiency-results.md)。両形式へ同じ可逆省略を適用し、毎区間JSONはToken11.51%、ログ11.27%減。全48条件で応答維持・誤断定0。Rは全中間単一区間欠落117問（旧78問とは別）を評価。Python145/145成功。時間差は小さく、形式固有の復元精度/速度優位は未実証。実観測取得やUnity統合は行っていません。

最新比較：[関係の更新・撤回と索引付きログ比較](docs/relation-log-comparison-results.md)。同じ正本・checkpoint・F/W/Rで両形式の復元応答が一致し、誤断定0。Fはcacheなしでも差分再生可能、W/Rは基底の有無で品質が変化。Python136/136成功。指定した13作者ケースでの構成検証であり、形式固有の復元精度優位は未確認。既存context/audio/Unityへの統合は行っていません。

最新実装：[基本関係の独立管理と関連性導出](docs/relation-lifecycle-results.md)。実験用scene-token-relations/1で発話対象・担当・工程依存の追加/更新/撤回を実装。同じ基本情報を持つ導出方式と関連性cache追加方式は、13作者シナリオのF/W195問・R78問で全問一致、誤断定0。Python126/126成功。完全snapshotを毎境界送る条件に限定し、旧context/audio/Unityへの統合・実通信・独立評価は未実施。

最新設計：[Scene Tokenの情報構成・関係・復元契約](docs/scene-token-information-contract.md)。状態/イベント/基本関係の正本、導出できるcache、対象/担当/工程依存関係、時間・欠測・種類別鮮度、評価分母を整理。今回は設計文書のみで、新形式や新機能を実装したものではありません。

最新評価：[状態キャッシュ送信間隔と復元品質](docs/cache-interval-results.md)。毎区間/2区間/5区間/なしを同じF/W/Rで比較。正答数F87/87/87/87（各87問）、W56/46/40/37（各87問）、R51/51/51/42（各63問）。全条件誤断定0。評価用JSON量・処理生時間を保存、Python114/114成功。固定した欠落位置・位相の作者模擬評価で、最適間隔・形式優位は未実証。以下の「最新」は各追加時の履歴。

最新実験：[構成要素の情報除去と受信側の問い](docs/information-ablation-results.md)。F全履歴条件、11模擬ケース87問。全情報87/87、状態キャッシュ除去87/87、イベント除去75/87、関係除去81/87、時刻除去71/87、根拠除去76/87。除去で回答不能になった問いを問別に保存し、誤断定は今回0件。残存データが同一でも正解が異なる4組を確認しました。Python102/102成功。作者期待値による開発評価で、独立評価・W/R条件・Token形式の優位性は未実証。運用用の新Token形式や音響機能は追加していません。

最新方針：[必要な意味情報と復元評価](docs/scene-token-information-requirements.md)。研究目的は、音声・空間・操作・工程情報を統合したScene Tokenを構成し、受信側で必要な作業情報を復元できることの検証です。状態・イベント・関係に時刻・根拠・欠測を付け、情報保持／情報復元／通信効率／活用可能性の4軸で評価します。原音声は別経路、意味的空間音声は活用例。LPFや遮蔽減衰方式は固定せず、次は必要情報・受信側の問い・情報除去による復元変化の検証を優先します。

2026-11-17後続：[Python Token→意味情報の復元→Unity音声制御](docs/scene-token-audio-bridge.md)をファイル再生で接続。既存context/1を保持し、明示的な発話対象・担当関係をscene-token-audio/1に追加しました。Pythonが保存Tokenを再読込して派生ビューを復元し、Unityが元TokenのSHA256・セッション・経路・順序を確認して利用します。`Assets/Scenes/TokenConnectedAudioPreview.unity` を生成済み。Python92/92、EditMode69/69、PlayMode15/15成功。直接C# contextデコード・実通信・ASR/TTS・実機/人の効果は未実装/未検証。以下の「未接続」は追加前の記録です。

2026-11-17：[意味的空間音声の構成・導入理由・評価計画](docs/semantic-spatial-audio.md)を追加。工程依存による聞き手別関連性を、3D音源の遮蔽減衰・ローパス緩和へ接続しました。通常空間音声／一律明瞭化／意味依存明瞭化を比較できます。Unityメニュー `Scene Token Audio > Create Semantic Spatial Audio Preview` で専用シーンを作成し、発話録音を割り当てて確認できます。EditMode69/69・PlayMode12/12成功。手動ラベルによるローカル実装で、Python context wire・音声通信・ASR/TTS・Quest聴取・人への効果は未接続／未検証です。

2026-11-16更新：実機なしの作業を優先します。[項目・型・更新条件の仕様](docs/scene-token-avsp-spec.md)、[C1〜C3オフライン評価と結果](docs/offline-scene-token-evaluation.md)、[論文概要草案](docs/paper-outline-avsp.md)を追加しました。今回のC1音声＋空間／C2操作追加／C3工程追加はscene-token-avsp/1として識別し、旧条件とは分けます。

2026-10-27：[最新研究方針と危険接近シナリオ](docs/rotor-warning-scenario.md)に基づき、通常時の関連度＋AIと緊急時の直接警告へ拡張します。危険領域への侵入・接近を判定する `EmergencyWarningPolicy` を追加しました。AI・通信・警告音声提示は未接続です。

統合仕様の候補は [4層Scene Token v1](docs/scene-token-integrated-v1.md)。既存Unity観測・collaboration・PC支援形式から共通viewへ変換し、原形式を維持します。checkpoint/deltaとUnity/別PCの完全接続は未完了です。

## 研究の中心

最新：[必要情報・重複・省略条件の監査](docs/scene-token-minimum-information-audit.md)。採用165,445 bytesを実ファイルから分解し、state 65,413／event 18,500／relation 68,348／meta・構文13,184 bytesと確認しました。A/B/Cの新形式はまだ実装せず、完全履歴・区間単独・欠落復旧の受信条件ごとに必要情報を整理しています。Python84/84成功。Git著者未設定のためcommitは作成できず、ローカルZIP＋Git bundleへ保存しました。

現在の作業：[再設計案](docs/scene-token-context-design.md)から「区間末既知状態＋直前イベント＋時間/根拠付き関係」を別版scene-token-context/1へ最小実装しました。[5方式の比較結果](docs/scene-token-context-results.md)：既存5模擬シナリオは同じ品質で復元できましたが、索引付きログよりデータ量・総処理費用が増え、優位性は未確認です。Python77/77成功。旧AVSPと実測結果は保持しています。

2026-11-16後続：[妥当性検証プロトコル](docs/avsp-validation-protocol.md)に、条件内復元と共通課題を分けた集計、失敗等の5シナリオ、通常イベントログ・全状態対照との比較を追加しました。Python63/63成功。現AVSPと通常イベントログの内容は一致しており、Scene Token固有の優位性や独立した人による正解評価は未実証です。

現在はScene Tokenの情報構成・状態復元・情報保持を中心に、実機なしで実行できるscene-token-avsp/1のC1〜C3評価を進めます。以下の支援履歴・依存関係による選択は既存の応用実装の説明です。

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
