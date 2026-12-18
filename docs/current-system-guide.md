# Scene Token システムの全体像と使い方

2026年12月14日のローカル作業版。研究用PC、実機収録用Unity、開発用AIの役割を区別する。

## 1. 何を調べるシステムか

VR作業を見ていない人が、どの部品を誰が扱い、何が変わり、どの工程で何を確認すべきかを復元できるようにする。必要な情報とその送り方を、復元の正確さ、欠落、通信量、待ち時間、支援への有用性で比較する。ドローン組立は検証用の作業例。

~~~mermaid
flowchart TD
  A[Quest 3 とコントローラー] -->|Quest Link| B[Fusion の組立シーン]
  B --> C[Unity 観測アダプター]
  C --> D[observations.jsonl]
  D --> E[Pythonで状態・工程・関係・根拠を更新]
  E --> F[支援候補と根拠]
  F --> G[熟練者ブラウザで確認・承認]
  G --> H[Unityで助言提示・解除]
  H --> I[支援履歴]
  E --> J[周期またはイベントで配送]
  J --> K[HTTPまたはHTTPS受信・復元]
  K --> L[保存・再生・比較]
  B --> M[録音 WAV]
  M --> N[終了後 Whisper small]
  D --> O[映像・独立注釈・性能CSVと照合]
~~~

支援とネットワーク配送は別経路。図は機能の関係を示す。全機能が一つのボタンで同時起動するわけではない。AI開発ツールは実験中の処理から独立している。

## 2. 開く場所

| 目的 | パス |
|---|---|
| 実機の収録 | %USERPROFILE%/Downloads/fusion-vr-training-2.0.6 |
| 収録用シーン | Assets/Training/Scene/Drone Training Capture.unity |
| 研究・開発・評価 | %USERPROFILE%/vr-scene-token-audio |
| 研究版のUnity連携ソース | Integrations/UnityCapture |
| Unity側の収録・表示など | Assets/Scripts/SceneTokenAudio |
| Python処理とテスト | Tools、Tools/tests |
| 試験用の入力と仕様 | docs/fixtures |
| PCの比較結果やAIの記録 | SceneTokenLogs |
| 保存版の参照先 | %USERPROFILE%/SceneTokenBackups/LATEST-vr-scene-token-audio.txt |

実機側の Assets/SceneTokenResearchIntegration/Runtime/Research/SceneTokenCaptureAdapter.cs は研究版と差がある。研究版の変更は別コピーで確認し、通常収録用のプロジェクトを直接上書きしない。研究版の新機能は実機側に導入済みとは限らない。

## 3. Scene Tokenの中身

例として部品Aをつかみ、取付点Bに近づけて「ここで合っていますか」と聞いた場合を考える。

| 情報 | 例と注意点 |
|---|---|
| 識別と時刻 | セッション、連番、時計、観測時刻。観測時刻と動作の物理的発生時刻には差があり得る |
| イベント | つかむ、離す、取り付ける、外す、工程の開始・完了 |
| 状態 | 部品の位置・回転、保持状態、工程の進捗。追跡不能と座標ゼロを区別する |
| 関係 | 部品と取付点、工程と部品、発話と対象。把持だけで発話対象を確定しない |
| 根拠 | 観測ID、取得元、失効時刻、競合、撤回、観測の欠落 |
| 支援 | 何を根拠に候補を作成し、誰が承認し、いつ提示したか。別の履歴として管理する |

接近は取付完了を保証しない。SDKの成立通知を確認する。発話対象が曖昧なら確認を求める。受信側で最新状態に戻れても、途中の操作をすべて再現できるとは限らない。

### 実装を読みたいとき

| 層 | 入口 |
|---|---|
| 生観測 unity-scene-observation/1 | [収録型](../Assets/Scripts/SceneTokenAudio/Capture/SceneObservationRecorder.cs)、[アダプター](../Integrations/UnityCapture/SceneTokenCaptureAdapter.cs) |
| 内部区間 scene-token-unity-observations/1 | [観測の変換・状態更新・照会](../Tools/unity_observation_pipeline.py) |
| 配送 scene-token-collaboration/1 | [配送形式](../Tools/scene_token_collaboration.py)、[送受信](../Tools/scene_token_live_preview.py) |
| 差分・列順共有 | [差分](../Tools/scene_token_window_delta.py)、[列順共有](../Tools/scene_token_columns.py) |
| 支援 | [起動管理](../Tools/run_scene_token_session.py)、[支援処理](../Tools/scene_token_work_support.py)、[熟練者画面](../Tools/scene_token_coach.py) |
| 学習と先読み | [学習](../Tools/scene_token_learning.py)、[工程候補](../Tools/scene_token_work_forecast.py) |

## 4. PCだけで配送を再現する

以下はPowerShell用。保存済みの自動操作23観測を使う。毎回新しい出力先を指定する。Quest、外部API、AIモデルは不要。

~~~powershell
Set-Location %USERPROFILE%/vr-scene-token-audio
$d = 'SceneTokenLogs/unity-observation-automation-v1-final'
$out = 'SceneTokenLogs/demo-' + (Get-Date -Format yyyyMMdd-HHmmss-fff)
python -B Tools/compare_preview_http.py "$d/source-observations.jsonl" "$d/config.json" $out --delta-checkpoint 4 --compare-columns
Get-Content "$out/result.json"
~~~

periodic は周期更新、event はイベント更新。末尾が _columns の条件は観測の同じ項目名を毎回送る負担を減らす。observations_replayed が23、短縮方式の identical_archive が true なら、同じ発行条件の従来版と受信ファイルが一致した。http_total_bytes は要求と応答の合計。ネットワークパケット全体の大きさや表示遅延は含まない。入力はこのPCの保存データに依存する。

## 5. Questでの初回収録

1. Quest Linkホームを表示し、Unity 6000.0.58f2で実機用Fusionプロジェクトと収録シーンを開く。
2. Scene Token → 実験管理で詳細設定の研究コードを確認する。マイク、収録後のWhisper、必要に応じて日本語認識器を確認する。詳細姿勢を測る試行は [実機手順](quest3-validation-phase.md) の設定も確認する。
3. 初回は「支援なし」。独立評価を行う場合は、手元と対象部品が映るGameビュー録画を先に開始し、試行IDと時刻を記録する。実験開始後に両眼表示、頭、左右コントローラーの追跡を確認する。
4. 同期用の持ち上げ・戻しを前後に入れ、通常の組立を行う。迷いがあれば自然に発話する。同期動作を採点から除く。
5. 「実験終了・保存」後に録画を止め、収録後処理を待つ。「ログ保存フォルダーを開く」と「結果・ログ検査」で確認する。実際に表示されたパスを使う。
6. observations.jsonl、scene-scope.json、録音した場合の session-audio*.wav、生成時の experiment-whisper.jsonl、性能CSV、動画を試行IDで対応付ける。録音の速報認識と終了後の文字起こしは別扱い。
7. 映像だけで判別できる操作と時刻を注釈者が先に固定する。後から部品IDと時計を対応付ける。ログから正解を逆算しない。[解析・採点コマンド](quest3-validation-phase.md)

## 6. 熟練者支援を使う

| 条件 | 使い方 |
|---|---|
| 支援なし | 観測・収録の確認。提案支援ワーカーは動かさない |
| 提案手法 | 工程・部品・取付先の対応を確認し、観測に基づく候補を熟練者が判断する |
| Scene Tokenなし（映像・音声） | 比較用。提案ワーカーは使わない。映像・通話経路を別途確認する |

対応表の警告が出たら「支援なし」で一工程を収録し、scene-scope.json と作業内容を照合する。「提案手法」で実験開始後、ワーカーの起動を確認し「熟練者画面を開く」。認証を求められた場合は利用者名 viewer と実験管理のパスワードコピー機能を使う。候補の根拠・部品・工程を確認して承認する。作業者側の提示と、終了後の提示・解除記録を確認する。

自動認識だけで助言の正しさを保証できない。工程の前提条件による候補列挙と、個人別の学習経路がある。実作業者の誤操作予測や支援効果は未実証。

## 7. 別PCへの配送と音声

[別PC受信](quest3-validation-phase.md) と [配信仕様](collaboration-v1-live-preview.md) を参照。受信側を先に更新する。両者に同じ SCENE_TOKEN_PREVIEW_SECRET を設定し、別PCでは証明書と秘密鍵、信頼するCAを使う。秘密値はコードやGitに保存しない。

~~~powershell
# 受信側。山括弧の値を実環境の値に置換
python -B Tools/scene_token_live_preview.py serve --listen "<受信PCのIP>" --cert "<証明書>" --key "<秘密鍵>" --archive-received "<新規受信JSONL>"
# 送信側。実際の試行に対応する設定を使う
python -B Tools/scene_token_live_preview.py publish "<観測JSONL>" --config "<設定JSON>" --server "https://<受信ホスト>:8765" --ca "<CA証明書>" --follow --all-windows --event-driven --delta-checkpoint 4 --compact-rows
# 配送終了後、受信側で履歴を確認
python -B Tools/scene_token_live_preview.py replay-archive "<受信JSONL>" "<新規出力JSON>"
~~~

--event-driven を外すと周期方式。--compact-rows は双方の対応が必要。差分の基底がない場合は全量で再同期する。欠落中の履歴回収は別の問題。全履歴再生を保留する場合がある。

[Photon Voiceによる通話](remote-study-voice.md) は別経路で、実験用シーンへの配置と両端の設定が必要。[意味的空間音声](semantic-spatial-audio.md) は文脈を音響提示に使う試作。録音、認識、双方向通話、空間音声の動作を個別に確認する。

## 8. 開発の進め方

Windows、PowerShell、Python 3.14.5、Git 2.54.0.windows.1、Unity 6000.0.58f2。VS Codeのタスクは [.vscode/tasks.json](../.vscode/tasks.json)。ローカルAIは Ollama の 127.0.0.1:11434 を使用。実装候補生成は qwen2.5-coder:7b、レビューは qwen3:4b。Codexまたは開発者が仕様、分担、採否、統合を判断する。前回のAider・OpenCodeは合成環境での試行。現在の標準ランナーはOllamaを直接呼ぶ。

~~~powershell
Set-Location %USERPROFILE%/vr-scene-token-audio
git status -sb
python -B Tools/local_agent_team.py doctor
python -B Tools/local_agent_team.py smoke
python -B Tools/plan_agent_reviews.py
python -B Tools/plan_agent_reviews.py Tools/scene_token_columns.py --run --limit 1
python -B Tools/local_agent_team.py review Tools/compare_preview_http.py --symbol CountedStream
python -B Tools/local_agent_team.py propose Tools/compare_preview_http.py --symbol CountedStream --docstring
# 直前に表示された実行IDを使う
python -B Tools/local_agent_team.py verify RUN_ID/1
~~~

計画はHEADと作業中ファイルを比較する。gaps は手動確認に残る範囲。未追跡で12,000バイト以下かつ複数定義のファイルはまとめて渡す。定義単位の対象は500,000バイト以下のファイル内で12,000バイト以下の定義。対象パスは Tools と Tools/tests 直下の英数字・下線のPythonファイル。--jobs 2 で独立ファイルを並行依頼できる。キャッシュ再利用を避けるには --fresh を使う。機密情報や収録データを依頼に含めない。

SceneTokenLogs/agent-team/実行ID/ の summary.json、usage.json、番号別の status.json と proposal.diff を見る。pending_human は要確認、revise は再検討、failed は処理失敗。verify は照合と表示のみ。採用する場合だけ手動で編集してテストする。C#はこのPythonランナーの対象外。

### テストと保存

VS Code の「タスクの実行」で Scene Token - Check development and transport を選ぶと関連テストをまとめて実行できる。PowerShellでは次の手順。

~~~powershell
Push-Location Tools/tests
python -B -m unittest test_local_agent_team test_plan_agent_reviews test_compare_preview_http test_scene_token_columns test_unity_observation_pipeline
Pop-Location
# 研究用Unityプロジェクトを閉じて実行
$env:SCENE_TOKEN_SUPPORT_TEST_PYTHON = (python -c "import sys; print(sys.executable)")
& ./Tools/Run-UnityTests.ps1
~~~

Unity結果は Logs/editmode-results.xml と Logs/playmode-results.xml。PowerShellでスクリプトが制限される場合は管理者の許可範囲で実行する。全Python試験は python -B -m unittest discover -s Tools/tests。関連50件と全試験を区別する。

復旧用保存スクリプトは Tools/save_scene_token_checkpoint.py。指定した --evidence のログだけが選択保存されるため、必要な旧証拠も指定する。復元時は manifest.json のハッシュを確認し、新しいフォルダーに展開する。ローカルGitとGitHubの履歴は分岐している。未コミットの研究資産を保護し、リセットや一括上書きを行わない。

詳しい資料は [開発環境](local-agent-team.md)、[レビュー計画](agent-review-plan.md)、[研究監査と測定結果](research-system-audit.md)、[再開メモ](RESUME.md)。
