# Current handoff ? 2026-12-19

The active resume is [../RESUME.md](../RESUME.md). Current progress: [report](progress-20261219-latest.md) and [chart](progress-20261219-latest.svg). Latest suite: **632/632 passed**. Overall project estimate: **90.5%**. Unity Editor/Quest and remote LAN checks remain pending. Historical entries below are retained as records and are not the latest state.

---

## 2026-12-17　PC支援とUnity形式の結合確認

[4層の契約・根拠・測定・残課題](pc-guidance-continuity-20261217.md)。誤部品・誤取付先と模擬姿勢差の案内、逐次予測、履歴照合、Unity形式への発話挿入と再開を確認。実Whisper・Ollama、Edge 2画面、HTTP 1,200更新。Python 559/559（55.258秒）。C# 47ファイルは単体コンパイル成功。暫定96/95/65/79/78、均等平均82.6%。長時間のメモリ、Unity PlayMode、実マイク、Quest、実LANは未確認。研究評価は保留。

## 2026-12-17 PC integration closeout

- Detailed status, Token contract, audio policy, launch/stop instructions, Unity/Quest handoff, and actual verification results: [docs/pc-system-integration-closeout-20261217.md](docs/pc-system-integration-closeout-20261217.md).
- PC launcher: python -B Tools/pc_system.py --port 8765 --no-ai; resume with --resume-folder <session-folder>. Use Ctrl+C for normal shutdown.
- Real local integration: saved `training-voice.wav` -> Whisper CUDA small (131.16 ms, `ドローンアセンブリーアクティーは開催`) -> Ollama `check_socket` (2.443 s) -> approved `取付先を一緒に確認しましょう。` -> `attached_after_approval` -> same-Session checkpoint restore. This was saved-WAV replay, not live mic.
- Full Python suite: 551/551 passed. Pose-only updates preserve same-ID support audio; release/work changes invalidate it. Injected startup failure also closed session children. Unity/Quest audio remains unverified.
- PC session runner start/close, Whisper server ownership, Ollama health/model check and Session restart were exercised. Existing Ollama was not stopped. Unity CLI/license and physical-device checks remain user-side.
- Voice policy: conversation remains deliverable across Token-version changes for up to 3 s and becomes central audio; support survives only pose-only updates for the same approved target and expires at 5 s. Unity local playback queue is capped at 1 s.
- Provisional progress: Scene Token 95%, communications 94%, learner VR 62%, expert support 74%, AI/audio/learning 73%, equal-weight total 79.6% (about 80%).
- Detailed run JSON: `SceneTokenLogs/pc-loop-20261217-145851-363767/real-whisper-ollama-integration.json`; full procedure and actual Token/AI/support output: `docs/pc-system-integration-closeout-20261217.md`.

## 2026-12-16　配置試験と履歴復旧

[引き継ぎ](../HANDOFF.md) ・ [新規評価](placement-results.md) ・ [Unity](receiver-unity.md) ・ [復旧](recovery-benchmark.md)。旧卓上やE1を合算しない。

## 2026-12-16　信頼性の追加評価

[引き継ぎ](../HANDOFF.md) ・ [新規16例](transfer-results.md) ・ [独立受信](pc-receiver.md)。Python 414件成功。旧64試行は再現扱い。

## 2026-12-16　PC共通ビューと構成比較

[現在の引き継ぎ](../HANDOFF.md) ・ [64試行とPC双方向支援](../RESULTS.md)。前回の時刻・採点・音声の3件を修正し、Python 403件成功。次は独立した受信検証と要約で失われる順序の評価。

## 2026-12-15 ローカル委譲の点検で中断

[保存時点・再開手順](local-batch-operation.md)。研究84/191、優先19/31。quality1215cの候補2件は未適用。音声の未完クリップ残留を含む新規試験3件が本体で失敗。前回の研究結果は下記。利用量削減率は未確定。


## 2026-12-15 第4段階 PC探索結果

[結果・再現方法](pc-phase4-results.md)。変更後3試行で計測本文約307 kB、通常更新24件の描画通知中央値25.91 ms。初回は約711〜721 ms。候補生成は6問中5件保留、誤取付注入6件を全て見逃し、合成した上板を上田と認識。Python60件、Unity70/27件成功。次は独立課題、対象語確認、初期化と定常時の分離計測、実XR原点対応。人への有効性は未確認。


## 2026-12-15 PC双方向支援の統合

[統合試験記録・再現手順](pc-support-integration.md)。Unity→HTTP→Edge→ローカルQwen3→模擬承認→Unity提示と解除を確認。Python43件、Unity70/27件成功。2画面の別試行では更新9回、Token本文14,428 B、生成開始から描画通知まで中央値132.76 ms。独立した正解と実機の人間への効果は未確認。次は同じ経路で部品別保持と履歴追加取得を比較する。


## 2026-12-15 部品別要約と履歴取得

[優先31項目と再現結果](priority-31.md)。既存64試行で部品別要約79,595 B、毎回照会92,459 B、操作履歴106,091 B、各832問正答。関連17試験成功。次は独立問題と、取付拒否から熟練者承認・初心者提示・再観測までのPC統合試験。ネットワーク遅延と実機効果は未評価。


## 2026-12-15 E1 PC探索・通信復元・ローカルAI

[条件・結果・再現手順](e1-pc-results.md)。64試行832問で操作履歴832、総回数付き要約768、通常要約704、状態512正答。旧5試行の再生成一致。固定74件と追加13件成功。Qwen3は拒否なしを全件保留。次は独立質問・人手注釈、部品別回数と履歴再取得の比較、末尾欠落時の再同期。実機・有効性・利用量削減は未確認。前回保存版141259のZIP検証済み。既存1420件の差分はAGENTS.mdとRESUME.mdのみ。新規文書4件を含め再保存。

## 2026-12-15 研究分担とE1準備

[継続方針・dot用初回依頼](dot-research.md)をローカル保存。dotへの登録・外部送信なし。設定はmedium。チェック済み27件。作業台5試験とリプレイ6試験を再実行し成功。12月14日保存のcomposition-20261214-140948-454617のa〜eで観測往復一致フラグが全て真。Edgeで各expert.htmlのCanvasと2部品の表示を確認。履歴と拡張要約の回答辞書は全試行一致し、把持回数は順に4,4,4,4,5。拡張要約は通常要約より計75 B増。保存結果の照合であり独立評価ではない。

E1案は状態のみ・全履歴・通常要約・回数付き要約を同一時点の同一観測で比較。質問群別の正答・誤答・回答不能率と試行別バイト数を報告する。次は独立した質問票と条件の事前固定、新規乱数系列の試行、独立注釈。前回保存版との作業ツリー照合、全工程の個別チェックポイント確認、Quest検証、利用量削減の測定は未完了。

## 2026-12-14 修士研究の中断チェックポイント

[191件の研究チェックリスト](masters-checklist.md)を作成。M1〜M3の35件は依頼文の項目、M4〜M15の156件は省略されていた明細を指定件数に合わせて補った作業案。試験範囲を限定して27件にチェックした。PC作業台の反復シナリオ5試行で、最終状態が共通でも履歴から把持回数・拒否・取外し・停止を復元できる差を確認。状態のみは40/55問、履歴・要約は55/55問。ただし追加の把持回数は要約に含まれず5/5問で復元不能。回数を明示した拡張要約は全件復元。情報構成に合わせた質問で、独立人手正解ではない。AI拒否判定は通常入力3/5、拒否イベントだけを渡す探索条件5/5。同じ入力のキャッシュ再利用を含み、独立反復ではない。先読み合計は次操作26/52、停滞35/37、誤取付の対象0。実験用FusionとQuestは未使用。

Pythonの固定74件、追加作業台テスト5件、Unity EditMode 70件・PlayMode 25件成功。直近の成果物は SceneTokenLogs/composition-20261214-140948-454617 と SceneTokenLogs/integrated-20261214-140950-433276。Unityリプレイはシミュレーション座標系を明示し、観測証拠に結び付いた向き表示を追加。作業ツリーとリプレイ表示の追加テストは未完了。次回はテストを実行し、5シナリオの全チェックポイント通過、リプレイHTML表示、拡張要約の質問を確認する。その後E1情報構成の条件と質問を独立に固定し、新しい乱数系列で評価する。

直前チェックで作業ツリーは前回保存版と未照合。チェックリストの「27件」は中断直前の更新より前に作成されたため、最新のチェック数と一致するか要確認。直近のCodex利用率は5時間枠88%、週枠28%。作業停止時に利用枠差分は採らず。## 2026-12-14 操作優先の更新集約

[集約比較](event-bursts-20261214.md)。既定無効。ドローン44,473→28,079 B、配電盤は5 msで変化なし。12条件で観測順と送信境界の状態が一致。次は分割追記・欠落回復。追加4試験と固定74試験が成功。

## 2026-12-14 独立キューと研究の並列試行

[実行手順とA〜D比較](parallel-development-20261214.md)。ローカル独立起動、依存・再試行・分離Worktree、固定PC比較を確認。外部AIの実通信、利用上限後の自動親交代は未確認。間隔4のイベントは64,687から44,473 Bへ。関連Python74件、研究Unity70・25件成功。次は異なる履歴での復元・待ち時間評価、複数の独立試行による学習評価。

## 2026-12-14 変更レビューと観測の配送改善

[変更レビュー](agent-review-plan.md)と[HTTP配送の列順共有](research-system-audit.md)を追加。間隔4でイベント往復量25.3%削減、受信記録一致。Python関連50/50、Unity EditMode 70/70、PlayMode 25/25。次は状態選択と到着遅延の比較。実機と独立注釈は未実施。

## 2026-12-14 ローカルAIのトークン削減

[定義単位の依頼とキャッシュ](local-agent-team.md)。CountedStreamレビューは合計1,225から290トークン、再利用時0。説明文の挿入と構文木照合を追加。ランナー8/8と実モデルsmoke成功。Unityと研究コードの変更なし。

## 2026-12-14 ローカルAI開発環境

[操作手順と検証結果](local-agent-team.md)。Ollama 2モデルで提案・レビュー、並行レビュー、差分照合を確認。ランナー単体試験4/4。実コードへの試験提案は不採用。研究の次の作業はHTTP比較の項を参照。

## 2026-12-14 HTTP通信量の再現

[監査報告の末尾](research-system-audit.md)に計測条件と再現手順を記載。Tools/compare_preview_http.py で保存23観測を再生。周期42,011 B、イベント86,636 B。結果は SceneTokenLogs/http-20261214-4/result.json。関連Python 31/31、Unity EditMode 70/70、PlayMode 25/25（SCENE_TOKEN_SUPPORT_TEST_PYTHON 指定）。次はイベント別の送信項目選択と復元品質の比較。別端末のパケット計測・Quest収録・独立注釈は未実施。

## 2026-12-13 現在の再開ポイント

直近の作業ツリー状態・保護事項・マルチAI委譲試験・復旧手順は[再開用ハンドオフ](SESSION-HANDOFF-20261213.md)を参照。整合性検査済みの作業ツリーバックアップは `%USERPROFILE%/SceneTokenBackups/LATEST-vr-scene-token-audio.txt` の参照先。

## 2026-12-13 CodexからローカルAIへの委譲試験

Codexを設計・タスク分解・差分レビュー担当とし、Windows上のaa-blinov版Agent Orchestrator MCPを介してAiderとOpenCodeへ合成タスクを委譲した。検証用ブリッジはcommit 592210510a517ba468bf211e22d7d2e9c7349c31。試験用コピーに、worktreeの保存先を試験フォルダ内へ指定する変更だけを適用した。OpenCodeは組み込みの自動承認を使わず、合成の対象ファイルだけを読み書きできる設定で起動。Aiderは対象ファイルを一つ指定した。推論先は127.0.0.1のOllama。研究ソース・ログ・認証情報を子へ渡していない。

並列に起動した初回のうち、Aider＋Qwen2.5-Coder 7Bは閾値判定の修正に合格。OpenCode＋同モデルは変更を適用せず、合否テストで棄却した。OpenCode＋Qwen3 4Bに切り替えた再試行で重複判定の修正に合格。新しい審査プロセスが保存結果を読み直し、変更可能ファイル、基点、評価用テストのSHA-256と独立実行を確認してから、合成リポジトリにだけ統合した。統合後は2件成功。実行時間・判定・取得できたトークン数を [委譲試験結果](../SceneTokenLogs/multi-ai-pilot-20261213/report.json) に保存した。

研究への本適用前に、既存のAGENTS.md、システム設計、監査、評価台帳を正本として参照する。タスクに基点のコミット、依存タスク、書込可ファイル、固定した受け入れコマンド、試行IDを記録する。親を交代するときは永続キュー、判定、差分ハッシュ、統合済みコミットから再開する。試験では独立したバックグラウンド実行と保存結果からの再開を確認した。別モデルの親への自動交代、依存タスクを自動的に解放する運用、研究リポジトリでの運用は別途検証する。


## 2026-12-13 ローカルAiderへの引き継ぎ

Codex枠を使わずに小規模な修正を続ける場合はOllamaのローカルQwenを使う。対象ファイルと受け入れ条件を指定して、既存の作業差分を確認してから実行する。参照範囲は対象コード・対応テスト・必要な設計書の該当箇所に絞る。監査の現在地は [総合点検](research-system-audit.md) の第9・10節を参照。

```powershell
$env:OLLAMA_API_BASE = 'http://127.0.0.1:11434'
& '%USERPROFILE%/.local/bin/aider.exe' --model ollama_chat/qwen2.5-coder:7b --no-analytics --no-check-update --no-auto-commits --map-tokens 0 'Tools/対象ファイル.py'
```

変更後は `git diff` で差分を見て、該当テストを実行する。Python全回帰は `python -B -m unittest discover -s Tools/tests`。実験は既存の固定評価・再生スクリプトを使い、評価条件を固定する前の自動最適化は保留する。AiderがPATHにない環境でも、上記のインストール先から起動できる。

PCでの検証では、Aider 0.86.2とQwen2.5-Coder 7B（Q4_K_M）で隔離したPythonファイルを編集し、事前に失敗したテストを通した。所要104.76秒（初回ロード込み）、モデルの配置は100% GPU、約5.1 GB。実験ログは `SceneTokenLogs/local-aider-smoke-20261213/result.json`。Unityで作業しながら推論した場合の負荷比較は未実施。


## 2026-12-08 224件の原文・ライブ配送・音声接続

[同一Unity条件の比較と個別台帳](research-live-purpose-20261208.md)。目的別7イベントのみをライブ送信し、受信側からヒント、SDK取付、取付観測の返送を確認。位置は明示要求で追加し、音声条件では合成質問・ヒントのローカル再生を同じセッションに接続した。181件の残存項目は[未完了タスク一覧](research-residual-tasks-20261208.md)に状態別で記録した。全作業状態と評価ログは `SceneTokenBackups/LATEST-vr-scene-token-audio.txt` が指すチェックポイントに保存。次は実モデルの反復、未知の課題、別SDK工程完遂と実通話・空間音響の段階。

## 2026-12-08 構成要因・別プロセス熟練者の検証

[構造×選択の比較、模擬熟練者のUnity接続、224 IDの台帳](research-composition-factors-20261208.md)。ポンプでは同じ観測を符号化する条件を揃え、選択と形式の効果を分けた。Unityの一手はHTTP受信と模擬熟練者を同じ物理セッションで通した。次は同じ作業課題で全区間同期と目的別配送を比較し、実モデルと音声再生が揃ったセッションで検証する。

## 2026-12-08 通信断と意味理解の再評価

[残存マイルストーンの比較](research-milestones-20261208.md)。取得・構成・理解・活用を評価出力で区別した。切断中の受信側キャッシュ、目的変更、状態更新の比較と、生成区間・送信周期の独立比較を追加した。次の実モデル実験では、モデル・指示文を固定した構成変更と、構成を固定した指示文の変更を別に評価する。

## 2026-12-08 Questなし研究サイクル

[Phase 1〜18の棚卸しと定量結果](offline-research-cycle-20261208.md)。別プロセスHTTPで欠落・重複・遅着後のToken復元、受信対話の根拠検証、音声文脈を確認。配電盤と保存Unityドローン観測で5方式の本文量を再比較。分離Fusionでは2作業目標と3シードの初回失敗・再操作を評価。引き続きGroq Freeの認証による反復、異なるSDK工程の完遂、独立収録と別PC統合を検証する。

## 2026-12-08 履歴取得・Unity要求待ちの再検証

[システム構成・今回の結果](research-resume-20261208.md)。固定時間・固定件数の感度を開発5照会で比較し、ポンプ合成v2の15条件で因果境界と増分復元を再監査した。Unityの旧ログは要求010の到着待ちで失敗しており、管理ソースに180秒待ちを反映し、PythonがUnityの失敗理由を報告するようにした。実モデルの補足とポンプ評価は既存のGroq Free台帳で再開する。Quest新規収録と独立注釈は引き続き優先する。

## 2026-12-07 実モデル構成評価の再開

ポンプ組立の合成セットで、索引検索とWorld Modelの取得観測を同じ形式でモデルに渡す別実験を用意した。既存バッチの完了後にUnity一手と履歴評価を起動する手順は[実モデルとUnityの試験記録](retrieval-model-and-unity-pilot-20261207.md)を参照。

Groq評価を固定したまま、目的・部品・関係に基づく履歴取得を独立したオフライン経路で比較した。[履歴取得とペルソナ試験の準備](purpose-history-development-20261207.md)を参照。

合成・Unity由来・補足の22件は実モデルで順次評価中。指示文、提示形式とモデル設定を固定した同条件ペア集計を追加した。固定1秒で欠ける作業履歴を既存のWorld Model照会と追加取得で再生した結果、送信周期との切り分け、根拠選択失敗の分類を[評価記録](semantic-composition-evaluation-20261207.md)にまとめた。

初回Groq応答の対象棄却は文字起こしIDの未引用で再現。引用要件を共通プロンプトに明記し、根拠検証は維持した。全情報／目的別の同条件比較、根拠の可用性、合成15件とUnity由来4件の無料枠での進め方は[構成評価の記録](semantic-composition-evaluation-20261207.md)を参照。第1回Questの新規人手収録と独立注釈を引き続き進める。

## 詳細観測・連続送受信・実機検証

研究の中心は，VR遠隔協調作業で目的・受信者・履歴条件に応じたScene Tokenの構成を明らかにすること。Unity・Fusion側に1 Hzの詳細姿勢記録を導入し，収録前に `Scene Token → Trial → Record detailed poses (1 Hz)` で有効化できる。部品・頭部はUnity世界座標，左右コントローラーはXR追跡原点座標を使用。閉じた区間の順次送信・受信保存・再生を同一PCで確認した。共有知識の版照合，根拠付きの質問候補，ペルソナの同一Play内の操作，独立注釈用照合器も利用可能。

最終確認はPython 267件，Unity EditMode 70件，PlayMode 25件。Fusion収録コードはコンパイル済み。次はQuest 3で通常操作を新規収録し，詳細姿勢の取得品質・負荷と目的別の必要性を確認する。実モデル，別PC・音声・Quest提示を含む統合試験，人による評価は未実施。手順は [Quest 3実機検証フェーズ](quest3-validation-phase.md)，実装変更は [引き継ぎ](handoff.md)。

## 次回作業：Scene Tokenの作業情報を研究概要へ反映

次の会議では11月30日15:01収録の65秒境界を使う。上部基板の取付は64.755秒で根拠ID末尾 `/30019`、Drone Assemblyの開始は64.796秒で `/30029`。近接時刻の観測であり、工程と部品の明示関係は未記録。保存点の `verification/meeting-token-65.json` にこの境界のToken全体と収録メタデータを収めた。音声通信では、発話→対象工程、聞き手→担当工程、工程→後続工程の関係を追加し、通常空間音声・一律緩和・関連発話のみ緩和の3条件で聞き取りと応答時間を比較する。音声制御はファイル再生で検証済み。実通話と聴取効果は未検証。[音声制御の構成](semantic-spatial-audio.md)

作業情報の基本構成を空間・操作・工程・取付関係と根拠に固定し、保存済み3収録で復元を照合した。研究概要には取付点から根拠をたどれる実例と、全履歴／最新のみ／中間欠落の更新後の結果を掲載する。次の検証は工程・部品・取付先を対応表に登録したQuest実機収録と独立注釈。仕様と数値は[構成比較](scene-token-composition-workbench.md#更新後の評価)。

## 今後の候補：発話終了ごとにWhisperで認識する

リアルタイム版は未着手。現行は収録中にWindows日本語認識で速報を出し、Unity Play終了後にWhisper smallで文字起こしを保存する。

1. Quest実機で「あー」と既知の短文を通常声・小声で収録し、発話時刻を記録する。現行の認識精度と、Play終了後のWhisper自動起動を確認する。
2. 実装時はPCの別プロセスにWhisperモデルを常駐させる。既存の発話検出で区間が閉じるたびに渡し、1件ずつ処理する。Unityは認識を待たずに描画と操作を続け、VR内は状態だけを表示する。処理が追いつかない区間はWAVを残し、収録後に回す。
3. Quest Linkの同じ作業でWhisperあり・なしを比較する。発話終了から結果までの時間、文字誤り率、無言区間の誤認識、CPU/GPUフレーム時間のp95/p99、欠落フレームと再投影を測る。暫定72 Hzでは1周期13.89 ms、Unityへの追加同期処理予算は0 ms。PCのGPUを使う場合も描画との競合を比較する。[フレーム予算と採用基準](quest-frame-budget.md)

## 2026-12-01 保存点：低音量の音声認識とQuest診断

11月30日17:34の試行では、84.68秒のQuestマイク録音と、位置・工程を含むScene Token 88個を保存した。操作は0件。発話検出を低音量に対応させ、Windows日本語認識器へ渡す音声を補正するようにした。同じ録音の発話候補5区間では、文字列が返った件数が補正前0件、補正後5件。元WAVと証跡ハッシュは保持する。正確さの照合と、音声候補のTokenへの追加は未実施。

Fusionに導入済み。次はQuest Linkホームを表示してから「Scene Token → 実験管理 → 支援なし → 実験開始」。作業台の表示、頭の追跡、部品把持、短い一文の発話検出と文字起こしを確認する。実験管理にはXR表示、追跡、両眼カメラの診断を追加済み。試験結果は[引き継ぎ](handoff.md)先頭。復元は最新保存先の RESTORE.txt を参照。

## 2026-11-30 最新保存点：音声付き実作業パイロット

研究概要の従来研究を3論文ごとに目的・方法・結果が分かる形へ修正し、参考文献を個別段落化。abstract-two-page.pdfを再生成し2ページを確認。次はQuestマイクで作業・発話を同時収録する。OSではOculus headset microphoneを検出。Unity Fusion Drone Training Captureシーンはロード済み記録がある。収録はまだ開始していない。保存点は `%USERPROFILE%\SceneTokenBackups\research-checkpoint-20261130-172600-286459`（最新ポインター `%USERPROFILE%\SceneTokenBackups\LATEST-vr-scene-token-audio.txt`）。Playでマイク連続収録・VAD発話WAVを自動保存する。詳細とUI手順は[音声付きパイロット保存点](checkpoint-2026-11-30-audio-pilot.md)。既存2 WAVは手動マーカー、文字起こし空、うち1件低音量。新規収録後はWAV品質/VAD/ASR/操作・工程との同期を診断。初心者VRと熟練者PCの完全な二者通話収録、独立正解による評価は未実施。

## 2026-11-25の保存点と再開順

次に進めるのは、Quest Linkの作業・日本語発話、別PCの熟練者画面、Photon Voice、実LLMを接続する一工程の通し試験。実操作用Fusionに観測・文字起こし訂正は導入済み。Photon Voiceはソースと配置メニューがあり、実験用シーンへの配置と両端設定が必要。準備から支援IDの照合までは[当日の操作順](unity-observation-integration.md#当日の操作順)、最新仕様と成果は[引き継ぎ](handoff.md)の先頭を参照。

直近のPython全体回帰229/229と、その後の構成・関係契約の対象試験10/10を確認。研究Unity EditMode70/70・PlayMode24/24、Fusion PlayMode18/18。最新の[保存済みQuestの構成比較](../SceneTokenLogs/composition-saved-quest-relation-path-20261125/composition.html)は1,596行、回答317・保留1,279、独立注釈による採点0行。同ログは通常組立1セッションで発話マーカー0。新規人手収録後に録画と独立注釈を結び付け、C1〜C6、64組合せ、受信条件、関係の代替を評価する。

保存先は `%USERPROFILE%/SceneTokenBackups/LATEST-vr-scene-token-audio.txt`。元の作業ツリーに未コミット・未追跡の変更がある。復元はバックアップ内の `RESTORE.txt` に従い、別のディレクトリで行う。既存200項目台帳と優先60項目は維持する。

## Scene Tokenの構成比較を再開する

2026-11-25の再開確認でPython回帰217件がすべて合格した。Fusionの既定の `SceneTokenObservations` では、保存済み実機セッション `d3f735a78b154bfc9dac91d5aa6b4d49` より新しい実機評価候補は確認できなかった。11月25日の記録はPC自動実行。保存済み実機ログは正常に終了し、101,240観測、把持269、解放269、取付62、発話マーカー0。これより古い実行ログ6件は時刻の単調性検査で拒否された。次は[収録手順](../Evaluation/dec12-research-materials/trial-protocol.md)に沿ってQuestで通常組立を録画し、新規収録のJSONLと録画を同じ試行IDに対応付ける。

[構成比較の定義・手順・保存済みログの結果](scene-token-composition-workbench.md) が入口。Quest試行ランナーの `--composition` で比較画面・JSONを出力する。保存済み実機ログで7照会×3受信条件×12構成を確認し、252行中85回答・167保留。次は新規の通常組立、再取付、発話のログと独立注釈を同じ試行IDで揃え、要求記録と評価に接続する。

## 以前の保存点（2026-11-24）

まず [研究進捗チェックポイント](checkpoint-2026-11-24.md) と [引き継ぎ](handoff.md) の先頭を読む。現在の160項目は完了62・部分完了89・未完了9。S項目は51完了／19部分完了。No.34の4状態区別を実装しPython199テスト合格。過去の2,781比較と時間粒度等の結果は維持。新規Quest人手収録・映像独立注釈は未実施。次はプロトコル記載の通常組立、取付→取外し→再取付、明示／曖昧発話を別セッションで収録する。未コミット変更を保持し、作業ツリーを初期化しない。

## 2026-11-24 A4概要の改稿と単独実機パイロット準備

- A4概要の第3節・第4節を、配線開始前に基板取付を確認する例で改稿。表1に構成要素のキャプションを追加し、図1は照会条件からの構成選択と受信判定、図2はScene Tokenと双方向会話の経路を示す。編集用HTMLとPDFは Evaluation/dec12-presentation/abstract-two-page.*。PDFはA4・2ページを確認済み。
- 単独パイロットの事前確認では、保存済みUnity自動観測を同一PCに再送し、区間5を受理してプレビューがHTTP 200を返した（13,137 B、往復25.897 ms、1回）。記録は SceneTokenLogs/quest-solo-20261124-124937。新規の人操作ログ・別PC配送・判断期限の計測は未実施。
- 次回は同一PCの受信・送信待機を再起動してから、Quest Link → Drone Training CaptureをPlay → 部品を1つ取付 → SDK工程完了を確認 → Finish observation recording。元JSONLとPC表示の根拠IDを照合する。稼働中の待ち受けプロセスは保存物に含まれない。

# 次回の再開メモ

## ??????????????2???????

???????????? vr-scene-token-audio?????????????????????????????????? research-results-synthesis.md??????????????????????????????????????????

?AI????40???????????39??31????8?????????1??????????????????????? research-validation-followup.md ?????????????????????ZIP???????????????????????????????? Evaluation/dec12-presentation/abstract-two-page.pdf ????HTML?Quest?PC??????????????????0/40????????????

???: %USERPROFILE%\SceneTokenBackups\research-session-20261123-151124??????????? RESTORE.txt ???????


## 作業区切り：発話・工程・部品の文脈復元比較

最終確認：比較追加後にPythonの全テストを再実行し、155件すべて合格した。

保存ログと明示指定の試験入力で、発話開始・終了・参照時点を観測連番で切り、発話対象と工程状態・部品位置の復元を比較した。関係分類に発話→部品（refers_to_part）と工程→部品（uses_part）を追加し、既存の観測ID、取得元、時刻を保持する。対象は指定より前に遡って確定させない。工程経由では一意に解決できる場合に限り、複数候補なら不明とする。

12問で生ログ・Scene Token・索引付きログは各12/12、根拠追跡10/12。状態のみは5/12。正答、保留、根拠ID、保存サイズ、30反復の照会時間は SceneTokenLogs/dec12-cycle3/speech-context-comparison.csv に保存。実行器は Tools/run_speech_context_comparison.py、試験入力と期待値は docs/fixtures/unity-observation-v1/speech-context-scenarios.json。詳細は docs/dec12-research-tracker.md。

再開時の確認は、Unity側の明示対象指定の取得方法、実SDKの完了通知とVR・PC間の時計対応。PCとVRの双方向音声、加工用音声の分離、緊急音声中継、意味的空間音声への遠隔接続は未実装。Unityの新規収録はEditorライセンス再認証待ち。概要とスライドの更新は保留。


## 最新方針：音声会話と作業文脈の表現・共有

研究テーマ「VR遠隔協調作業（意味的空間音声・通信手法）のためのScene Tokenの構成」。研究の問いは、音声で会話しながら進むVR協調作業について、発話と作業の文脈を受信側がどこまで正確に復元・共有できるか。AI助言の加工と意味的空間音声は、その作業文脈を使う応用例とする。

通常の音声会話は初心者VRと熟練者PCの双方向通話で直接届ける。熟練者が加工用に指定した音声は通常通話と分離し、Scene Tokenを参照する支援経路へ渡す。熟練者が明示した緊急指示は原音声を優先中継し、AIやToken処理を待たない。通常通話は支援処理中も継続できる構成とする。

構成は既存の5分類を基準とする。発話ID・話者・観測時刻はイベントとメタ情報、工程への発話対象と聞き手の担当は関係、部品位置は状態で表現できる。発話と作業イベントの時間関係は同じ時計で記録された観測時刻から導出する。別端末の時刻を比較する際は同期の方法と誤差を確認する。追加検討は、発話から部品への対象参照、工程と部品の対応、対象の取得元・根拠（明示入力と推定の区別）。既存仕様で表現できる項目を先に使う。

研究評価では、発話対象、発話時点の作業状態、担当との関連性、対応する部品位置を受信側で確認する。対象不明、発話中に工程が更新される場合、観測欠落を含め、事前の正解、判定保留、根拠IDを記録する。音声提示の使いやすさと助言加工の結果は応用評価として記録する。

適用実装の順序は、①双方向通話、②Tokenによる作業状況共有、③発話と工程・部品の関連付け、④加工用助言の音声分離、⑤適用・停止・保留の判断接続、⑥緊急音声の優先中継、⑦意味的空間音声の検証。遠隔音声の接続は未実装。既存の3図への反映は未実施。


## 最新チェックポイント：研究進捗と遠隔音声設計

研究テーマ「VR遠隔協調作業（意味的空間音声・通信手法）のためのScene Tokenの構成」。

- 保存ログで確認済み：Unity観測 → scene-token-unity-observations/1 → 受信・復元 → ローカルHTMLプレビューで根拠IDを展開。取付と工程完了は別々の根拠で扱う。独立した工程完了の例は自動試験マーカー。
- ローカル実装済み：工程状態・前提関係・根拠を参照した通常助言の適用／停止／保留。遠隔通信とVR提示への接続は未実施。
- 比較評価：保存ログの3方式では生ログ15/15、状態のみ6/15、Scene Token15/15。観測欠落・複数前提の追加試験は試験入力。直近の59行比較では、出力上の根拠ID除去で判定変化0/5、元の工程状態または前提関係の根拠観測除去で各2/5が保留へ。全体Python155件合格の記録あり。直近変更後は対象10件合格。
- 遠隔音声の設計案：初心者VRと熟練者PCは双方向の音声通話で質問・聞き返し・説明を続ける。熟練者が加工を指定した助言だけを別経路でAI支援へ渡し、Scene Tokenで対象と適用条件を確認する。加工用の原音声は通常通話へ流さない。明示フラグ付き緊急音声は原音声を優先中継し、Token・AI処理を待たない。これは最新の設計案で、既存の3図には未反映、音声通話・加工用音声・緊急経路は未実装。
- 保留：Unity Editorのライセンス再認証、新規実組立ログ、実SDKの工程完了通知、実機からPC表示までの通し確認。意味的空間音声と学習効果の実利用評価は未実施。概要とスライドの更新は保留。
- 再開時は研究比較の続きを優先する。評価の詳細は docs/dec12-research-tracker.md。遠隔図を触るときは双方向通話と加工指定の経路を反映する。


## 2026-11-19 研究サイクルと直近の検証

研究題目「（VR）遠隔協調作業（意味的空間音声・通信手法）のためのScene Tokenの構成」。

構成図の整理 → Scene Tokenの設計 → 実装 → 動作確認 → 比較評価 → 改良。確認済みの部分を維持し、問題が見つかった箇所を修正して再確認する。研究の中心はScene Tokenの構成とその妥当性。AI仲介、意味的空間音声、学習支援は有用性を検証する応用とする。

- 設計：通信の基本方針とTokenの5分類・7項目の候補は整理済み。3図の最終統一が残る。
- 実装済み：ローカルのToken生成・復元。既存の支援プレビューはローカル支援セッションを表示する。
- 保存ログで確認済み：取付のみで完了に変わらず、明示完了マーカーのある自動取得ログでは完了と根拠IDを復元。今回の既存テストは10件合格。
- 新規実機で確認済み：今回の一連の経路には該当なし。実SDKの完了根拠とPC画面からの逆引きは未確認で、第1段階全体は保留。
- 未実装・未接続：復元結果からPCプレビューへの入力、初心者から熟練者への直接通信、通常助言と作業文脈の接続、明示フラグによる独立した緊急中継。
- 評価：今回の仲介シナリオでの情報項目・表現形式の比較、意味的空間音声、学習効果の実験は未実施。過去の別条件での比較結果は各記録を参照。

優先順は、①復元した工程状態・イベントIDのPC表示、②新規Unity取付の収録と生成から表示までの確認、③直接質問、④通常助言とScene Tokenの関連付け、⑤熟練者が明示した緊急フラグでの原文優先中継。通し確認後に、同じ場面で情報項目を一つずつ外す比較に進む。

進捗報告には、前回からの差分、確認範囲、未解決点、次の検証を記す。「実装済み」「保存ログで確認済み」「新規実機で確認済み」「未実装」を明示する。


## 2026-11-19 作業再開チェックポイント

研究題目「VR遠隔協調作業(意味的空間音声・通信手法)のためのScene Tokenの構成」。進捗報告と概要は、作業情報の構成・復元と初心者・熟練者への支援を中心に書く。遮蔽・減衰・ローパスフィルタは説明から外す。ユーザー向け報告にファイル名・パス・参照リンクを並べない。

### 実装済み
- Unity/Fusionで位置、把持・解放・取付・解除、SDK工程を収録。発話と対象、担当、工程依存は明示入力。セッション、時刻、連番、根拠、欠測を保存。
- Pythonで1秒ごとのScene Tokenを生成し、工程・操作履歴・対象・担当・作業上の関連性を復元。関係の追加・更新・撤回に対応。根拠不足は保留し、欠落後は完全なチェックポイントから現在状態を復元。ローカルファイル経由でUnity向け出力まで接続済み。
- ローカル支援試作は、工程・前提・質問カテゴリ・つまずき・確認済み知識から、見守り、短いヒント、確認質問、熟練者引継ぎを選択し、字幕と登録済み録音を出力。熟練者PCプレビューに工程・前提・担当・直近操作を表示。
- 支援前後の状態・提示内容・根拠・成否・再試行・介入を保存。同一条件で失敗が続けば早めにヒントを出し、自力成功が続けば自発的なヒントを減らす初期ルールを実装済み。
- 別ブランチの組立自動化は32部品・31箇所の取付を3回完了。復元比較・データ量測定・シナリオ検査の実装と記録は以下の11月17日各節を参照。

### 再開するときの最初の作業
実際の組立SDK通知と支援用の工程IDを対応付け、組立観測・復元結果から支援コントローラーを更新する接続を一工程で通す。例は配線を始める初心者に、未完了の基板取付を確認するよう促す流れ。続いてVR内の質問と字幕、熟練者PCへの進捗同期と引継ぎ、助言後の結果記録をつなぐ。現在は観測・復元系と支援試作が個別に動作。新規の人によるVR協調作業収録、二端末・Quest単体、支援効果の確認は残っている。

### A4・2ページ概要
全体を構成できる執筆材料がある。紙面配分案は背景・目的15%、提案手法45%、実装と利用場面20%、動作確認と残作業10%、参考文献10%。提案手法に構成図を1点置き、配線前の確認を例に、観測→Token構成→復元→支援判断を説明する。動作確認は完成した経路を中心に記載し、支援判断はローカル試作として説明する。Word提出様式への配置と最新版の分量は未確認。

## 2026-11-17 Unity観測→Token→復元→既存音声接続（最新）

ユーザー指定で実観測取得への接続を実装。入口docs/unity-observation-integration.md。研究側SceneObservationRecorderと、実操作用Fusionの既存AssemblyCaptureRecorderへつなぐSceneTokenCaptureAdapterを追加/導入済み。SDK/Prefab/保存シーン/音響ロジックは保持。位置/操作/SDK工程/明示発話/独立関係/欠測をJSONLへ記録。Tools/unity_observation_pipeline.pyが1秒TokenとF/W/R復元、既存replay形式へ変換。新規Unity自動取得23観測6Tokenで作者15問F15/15 W12/15 R6/8、誤断定0。旧callback24件も正規化106観測78Tokenへ接続（独立期待値なしでaccuracy=null、発話/担当を追加しない）。新規人VR収録は未実施でマイルストーン4は未完了。Python155/155、研究Unity69/69・19/19、分離取得モジュール2/2・17/17成功。採用SceneTokenLogs/unity-observation-{automation,archive}-v1-final、選別Evaluation/unity-observation-v1。次は実操作側Drone Training Captureで記録し、明示マーカーと独立注釈を付けて評価。手順/ID/停止方法は新文書。実音声/二端末接続/Quest単体の検証は未実施。commit/pushなし。

## 2026-11-17 同品質の重複削減・欠落位置比較（最新）

ユーザー方針に従い両形式へ可逆compactレイアウトを追加し、同品質のJSON量/時間/単一区間欠落を比較。入口docs/relation-efficiency-results.md、事前契約relation-efficiency-protocol.md、Tools/relation_efficiency.py。checkpoint1/2/5/なし、F/W各195問、Rは全中間欠落位置を試して117問（旧78問とは分母別）。両形式/両layout全48条件の応答一致・誤断定0。正答F195/195/195/195、W195/117/39/39、R117/78/0/0。Token毎区間103295→91406 bytes(11.51%減)、ログ106286→94306(11.27%減)、内容は完全可逆。時間差は小さく高速化は主張しない。品質signatureと同品質非劣解を保存。採用SceneTokenLogs/relation-efficiency-v1-final、選別Evaluation/relation-efficiency-v1-final、2912JSON hash照合、Python145/145成功。初回-v1は不要コピー整理前の診断で性能不採用。旧形式/Unity/実観測/音声接続に変更なし。次は実観測の取得/注釈契約を準備して模擬と分離評価。commit/pushなし。

## 2026-11-17 関係構成・索引付きログ比較（最新）

ユーザー指定で同情報・同F/W/R・同checkpoint機会の比較を実装/実施。入口docs/relation-log-comparison-results.md、事前契約docs/relation-log-comparison-protocol.md、Tools/relation_log_comparison.py。既存13作者ケース195問（R78問）。checkpoint1/2/5/なしの正答は両形式共通でF195/195/195/195、W195/117/39/39、R78/39/0/0。全24条件誤断定0、応答全体一致。Fは差分のみ再生可、欠落後基底なしは保守的unavailable、完全checkpoint＋後続連続更新で再開。正本=更新宣言、cache=関係/工程/根拠snapshot、関連性=導出。全発行bytes token103048/70496/37062/21227、log106039/73487/40053/24218。形式固有の復元精度優位は未確認。採用SceneTokenLogs/relation-log-comparison-v1、選別Evaluation/relation-log-comparison-v1。1352JSON hash照合、Python136/136成功。旧context/audio/relationsとUnityは変更/統合なし。次は独立正解・細粒度有効性/部分復元・長いシナリオを検討。commit/pushなし。

## 2026-11-17 独立基本関係の実装・比較（最新）

ユーザー指定で3基本関係の追加/更新/撤回と関連性導出を実装。入口docs/relation-lifecycle-results.md、Tools/relation_scene_token.py、run_relation_comparison.py。別実験形式scene-token-relations/1で、既存context/audio/Unityは変更なし。13作者シナリオ、0〜4秒、完全snapshot毎境界。deriveと同じ基本情報＋送信側関連性cacheのdirectを比較。両方式F/W195/195、R78/78正答、誤断定0、追跡判定全一致。全発行JSON derive98258/direct120698 bytes。採用SceneTokenLogs/relation-lifecycle-v1、選別Evaluation/relation-lifecycle-v1/report.json、312配送hash検証、Python126/126成功。根拠参照先欠落は値とtrace_completeを分離。snapshotなしはunavailable（差分のみ再生未実装）。今回の全問一致は完全snapshot条件。次はsnapshot保持費用/契約と旧bridge統合前の同情報検証。音響高度化/実通信/Unity試験/commit/pushなし。

## 2026-11-17 情報構成・関係の設計整理（最新方針）

ユーザーの最新指示は機能追加よりScene Tokenの情報構成と関係の定義を優先。設計基準docs/scene-token-information-contract.mdを追加。状態/イベント/明示関係/派生cacheの正本と重複、refers_to・assigned_toの独立性、requiresの向きQ→前提P、更新/撤回/欠落、種類別有効性、5状態/適用外、指標の分母と全データ量会計を定義。現bridgeは既に基本情報からrelevantを導出しUnity派生ビューへ出すが、基本関係の独立更新/撤回は未実装。今回文書のみで新schema・受信器・実験・再テストなし。最後の機能試験114/114を維持。次は属性別保持条件と独立関係の期待値を固定してから比較実装。既存データ/形式/未コミット作業を保持、commit/pushなし。

## 2026-11-17 状態キャッシュ間隔比較（最新）

ユーザー指定で毎区間/2区間/5区間/なしを比較。入口docs/cache-interval-results.md、Tools/run_cache_interval_comparison.py。採用SceneTokenLogs/cache-interval-v1-final、選別Evaluation/cache-interval-v1/report.json。state_endだけ間引きbefore_known固定（前no_stateとはbytesが異なる）。bootstrap番号0に位相固定、最終強制なし。品質F87/87/87/87、W56/46/40/37（分母87）、R51/51/51/42（分母63）。全12条件誤断定0。F全発行JSON237135/198312/171640/156887 bytes。116投影hash照合、Python114/114成功。受信器は最後の欠落後のsnapshot＋後続イベントを順再生。旧cache-interval-v1は重複復元整理前の診断、性能は-final採用。運用形式/Unity/音響変更・commit/pushなし。次は位相/欠落位置依存性と独立注釈、同条件ログ比較。5秒が十分とは結論しない。

## 2026-11-17 F/W/R比較完了（最新）

今回のユーザー指示でF/W/R比較へ再開。入口はdocs/reception-ablation-results.md、実装Tools/run_reception_ablation.py、採用SceneTokenLogs/reception-ablation-v1/report.json。1秒・W最終区間・R中間1区間欠落・再取得なし。密集4ケースは中間区間がなくR適用外。全情報/状態除去の正答はF87/87→87/87、W56/87→37/87、R51/63→42/63（各8問の適切な不明回答を含む）。全18条件誤断定0。現在状態は全情報F26/W26/R18問すべて正答、状態除去では26/13/14問。count/historyは履歴不完全時に保守的に棄権し、情報理論上の不能数とは呼ばない。Python108/108成功。Unity変更・性能比較・commit/pushなし。以下の「W/R未実施」は以前の保存時点の記録。次は独立注釈、保守性/欠落位置依存性、その後同一配送条件のログ比較。

更新：2026-11-17。作業場所：%USERPROFILE%/vr-scene-token-audio。

## 研究方針

研究中心はScene Tokenの構成・必要意味情報・受信側復元。状態/イベント/関係に時刻・根拠・欠測を対応付ける。原音声は別経路、意味的空間音声は活用先。LPF/遮蔽の高度化、新しい運用Token形式、通信量削減を次の成果として先行させない。

## 完了済みと結果

- Pythonのcontext/1を生成・復元し、派生ビューをUnityへ渡すファイル再生を接続済み。C#の直接context復号やネットワーク通信ではない。
- 情報除去実験：全履歴F条件、11模擬ケース87問（既知79/不明8）。全情報87/87、状態キャッシュ除去87/87、イベント除去75/87、関係除去81/87、時刻除去71/87、根拠除去76/87。誤断定0。
- 状態キャッシュは全履歴から再生成できた。状態の意味情報が不要とは結論しない。イベント/関係/時刻/根拠について同一残存データ・異なる正解の対例4組を確認。
- 最終実行Python102/102成功。Unityは接続追加時のEditMode69/69・PlayMode15/15成功。除去実験ではUnity変更なし。今回の進捗保存では再テスト/新実験を行っていない。

## 正本・入口

|内容|場所|
|---|---|
|必要情報・問い・受信条件|docs/scene-token-information-requirements.md|
|情報除去の手順・結果・限界|docs/information-ablation-results.md|
|実験コード|Tools/run_information_ablation.py|
|固定入力/作者期待値|docs/fixtures/information-ablation-v1/suite.json と同ディレクトリ|
|採用した全投影・レポート|SceneTokenLogs/information-ablation-v1-final/|
|選別保存したレポート|Evaluation/information-ablation-v1/report.json|
|Python→Unityの接続仕様|docs/scene-token-audio-bridge.md|
|接続済みシーン|Assets/Scenes/TokenConnectedAudioPreview.unity|
|詳細な作業履歴|docs/handoff.md（古い「未実施」記述は履歴）|

## 次に行うこと

1. 現在の87問と結果を確認し、本評価で必要な問いを固定する。現在は作者作成の開発評価で独立正解ではない。
2. 独立注釈のため、観測資料・問い・回答基準を用意する。第三者レビュー完了と取り違えない。
3. W（区間単独）/R（欠落復旧）について受信者が保持できる履歴、共有catalog、再取得予算、問ごとの鮮度を定義する。
4. 定義した条件で情報除去を拡張する。新しい条件の比較前に重複削減を先行させない。

未実証：独立データへの一般化、W/R、担当/関係更新と撤回、複数空間pair、実通信、Quest、参加者の理解改善、形式固有の優位性。既存contextが索引付きログより大きかった結果を維持する。根拠IDの追跡を信頼性の実証と呼ばない。

## 再開時の確認・実行

```powershell
Set-Location %USERPROFILE%/vr-scene-token-audio
git status --short
git rev-parse HEAD
python -m unittest discover -s Tools/tests -p 'test_*.py'
```

保存時HEADは68bf959040cdad77d2da5bb519f50824f6cb84d7。コード・文書・評価に未コミット/未追跡ファイルがある。保持したまま再開する。Git著者は未設定で、設定変更・commit・pushはしていない。

実験を再実行する場合、既存結果を上書きしない未作成の出力先を指定する。

```powershell
python Tools/run_information_ablation.py docs/fixtures/information-ablation-v1/suite.json SceneTokenLogs/information-ablation-resume-new
```

Unityは6000.0.58f2。C#変更時はTools/Run-UnityTests.ps1で結果XMLまで確認する。実行ポリシー/ライセンス権限の制約があったため、前回は承認されたプロセス限定実行で検証した。保存のみでUnity起動・再試験は不要。

## バックアップと復元

最新保存先は%USERPROFILE%/SceneTokenBackups/LATEST-vr-scene-token-audio.txtを参照する。各保存先にsource-and-evidence.zip、history.bundle、manifest.json、worktree-status.txt、差分、RESTORE.txtがある。

ZIPには未コミットのコードと実験結果を含む。bundleだけでは最新作業は復元できない。別の空ディレクトリへ履歴を復元して保存HEADに合わせ、ZIPを展開する。manifestのSHA256と削除済み追跡ファイル一覧を確認する。現在の作業フォルダーへ不用意に上書きしない。
# 2026-11-20 現状保存チェックポイント

## 研究の現在地

研究の中心はVR遠隔協調作業におけるScene Tokenの情報構成・選択原理。Scene Token v1と既存のUnity/HTTPS運用経路は比較基準として保持する。実機・Quest・別PC・外部LLM・人による独立評価は未検証または保留であり、合成ケースの結果を人間の学習効果や一般的な優位性として扱わない。

## 直近で保存した実装・評価

- `Tools/compare_composition_contract.py` と `docs/fixtures/composition-contract-cases.json`：構成選択器と判断器を分離したローカル比較。選択器は要求条件（作業・役割・進行段階・利用目的・期限等）から情報表現・配送方式を決め、期待値や判断器の参照項目を参照しない。比較基準の参照項目抽出方式、全情報方式、要求条件表方式を保持する。
- 評価は作者作成の合成ケース。全情報は判断器A/Bとも13/13、参照項目抽出基準はA 13/13・B 3/13、要求条件による事前選択はA/Bとも11/13。期限切れ・古い根拠の4判断は適切に保留し、誤断定0件。要求条件方式は12,510 B/48項目、全情報は7,058 B/84項目。ケース数が少なく、表現方式によって全情報より大きくなる場合もあるため、優位性は未確立。
- 位置の相対値、発話対象、操作、工程状態、対象関係を単独で変化させる合成対照を追加。相対位置の変化はA/Bの判断を変え、発話対象と対象関係はB、操作はA/B、工程状態はBの判断を変えた。作業現場での有用性を示す結果ではなく、実観測の独立評価も未実施。
- 構成選択の統合仕様は `docs/scene-token-composition-contract.md`。既存v1変換・Schema検証を利用し、実験用エンベロープにsession、観測時刻・版、照会版、根拠ハッシュを持たせる。ローカル初回配送と追加取得、期限・鮮度による保留を扱う。従来Unity実運用経路との統合や実通信は未実施。
- 図は `docs/research-system-design.md` と `docs/figures/research/`。構成・システム・データフロー・アクティビティ図を更新し、SVG/PNGを出力。設計段階とローカル試験実装、未検証の実運用経路を区別する。
- 独立採点用40件は `SceneTokenLogs/research-framework-review/independent-review-submission.zip`。ZIPは回答用入力・採点基準・空の回答様式で、作者の正解キーを含めない。回答はまだなく、独立採点0/40。ZIPのSHA-256は `4d95e60f770660c0cdc50b9ad293f641ad832a4e50670c0bca98d1e1ce7a4722`。回答取込器は `Tools/import_scene_review.py`、未回答の取込状態は `SceneTokenLogs/research-framework-review/independent-import-status.json`。
- 直近のPython回帰確認は179/179件合格。これは実装試験であり、研究仮説や人間への効果の証明ではない。

## 再開時の次の作業

1. `git status --short --branch` を確認し、保存時の未コミット変更を保持する。現チェックポイントでは `main` が `origin/main` に対して4件先行・13件遅れ。自動的なpull/pushや履歴書換えをしない。
2. 新しい実験を始める前に `docs/scene-token-composition-contract.md`、`docs/research-evaluation-register.md`、本ファイルを読む。
3. 独立採点の回答が届いた場合のみ、ZIPを維持したまま `Tools/import_scene_review.py` で取り込み、回答者評価と作者の期待値を分けて分析する。
4. 次に必要な研究作業は、既存の独立採点パッケージの提出・回答待ち、異なる判断規則・未使用作業での選択表の妥当性評価、評価表と改善台帳への記録。実機試験は引き続き保留。

## 保存物

`%USERPROFILE%/SceneTokenBackups/research-session-20261120-final/` にソース・資料・fixtures・Evaluation・SceneTokenLogsのチェックポイントを保存する。Unity/Pythonの依存キャッシュ `SceneTokenLogs/plot-tools` と `SceneTokenLogs/research-diagram-tools` は除外。`manifest.json` のSHA-256、`source-and-evidence.zip`、`history.bundle`、`worktree-status.txt` を照合して復元する。GitHubへのpushは行わない。

## 2026-12-07 保存点：実モデル・物理ペルソナ・履歴評価

この保存点では新しいGroq評価を開始していない。22件バッチは同条件で完了し、文字化けした補足3件を除く19件のみ有効な同条件比較として扱う。全情報／目的別は意図19/19・17/19、対象4/19・7/19、誤認識3件ずつ、適切な保留6件ずつ、必須根拠21/22群ずつ。入力は106,188 B／99,517 B（6.28%減）。詳細は[構成評価](semantic-composition-evaluation-20261207.md)。補足3件は日本語を復元したv2で別途再評価中。

ポンプ組立の未知場面評価は、v1の発話文字化けを検出して無効扱いとし、復元したholdout-v2を用意済み。15条件の監査では1条件あたりの最大ローカル予約が7,567トークン。実モデル評価の開始前にGroq Free共通台帳の空きを確認する。全体手順と既存評価からの分離は[履歴・Unity試験記録](retrieval-model-and-unity-pilot-20261207.md)。

分離Fusionコピーでの実モデル一手試験は、Groqによる候補選択、Unity把持、初心者質問、熟練者の確認・助言、および取付先へのMoveHand要求送信まで進んだ。最後の要求にはUnity SDKの応答がなく、45秒でタイムアウトしたため取付成功・工程完了は未確認。分離コピーだけの待ち時間を180秒に延長した。通常のQuest収録プロジェクトは変更していない。作業記録とログ位置は[履歴・Unity試験記録](retrieval-model-and-unity-pilot-20261207.md)。

Groq Free共通台帳の直近24時間使用量は16:00 JST時点で195,415トークン、ローカル上限200,000に対する残り上限は4,585。追加の履歴評価はその後ローカル上限で停止し、評価用データへの実応答は未完了。上限回避・有料APIへの切替・台帳リセットをせず、予約可能量が回復した後に `Tools/Run-GroqPhysicalAndHistoryPilot.ps1` の出力先を維持して再開する。APIキーはログや文書に保存しない。

現時点の変更は未コミットで作業ツリーに保持されている。`git diff --check` は通過（改行コードの注意のみ）。直近の全Pythonテスト299件成功。保存時の実行結果・制約・Unityコピーの状態は[履歴・Unity試験記録](retrieval-model-and-unity-pilot-20261207.md)とこのメモを参照する。

## 2026-12-14 整理

[研究資料索引](README.md)を追加し、[再開前点検](research-status-20261214.md)にGit分岐、チェックリストの由来、次の検証を集約。既存ソース、Unityプロジェクト、研究ログは移動・削除していない。今回の資料変更後は新しい復旧チェックポイント未作成。

## 2026-12-17 F2増分処理の実装記録

- F2を追記イベントごとに更新する `Tools/incremental_f2_history.py` を追加。部品別操作数・grab数・失敗数、現在保持中の部品、直近操作/拒否、イベント連鎖ダイジェストを維持する。
- Scene Tokenのoperation_orderは部品ごとの直近256操作と明記し、全体順序を要する判定には使わない。完全連続履歴が確認できるときだけ累積件数を提示する。欠落後は件数を不明とし、古い詳細はアーカイブ取得に委ねる。
- 連続Trial更新で毎回全履歴再生とのF2一致を確認。ギャップ時のheld状態解除、全体順序の抑止、256件上限と300件累積カウントを検証。
- 1,000 pose更新のlocalhost合成HTTP試験はfull replayと一致。F2増分更新中央値0.025ms、p95 0.032ms。全履歴参照F2合成はsequence 1007で単発31.008ms。実ネットワーク/Unity/Quest測定ではない。
- 進捗率は据え置き: Scene Token 85%、通信 80%、初心者VR 55%、熟練者支援 65%、AI/音声/学習55%、全体68%。
- 残件: 長時間の操作イベント列専用試験、プロセス再起動/Checkpoint復元後の一致、他の全履歴走査の増分化、差分状態取得、実Unity/Quest/二端末検証。
- 詳細: `docs/f2-incrementalization-20261217.md`。テスト再実行結果は全体テスト完了後に追記する。
- 最終全体テスト: `python -B -m unittest discover -s Tools/tests -p "test_*.py"` が **524/524成功 (47.375秒)**。変更後に再実行済み。
- 1,000 pose更新localhost合成HTTP確認: full replayと一致、F2増分更新中央値0.025ms/p95 0.032ms、full-history F2参照(sequence 1007)単発31.008ms。Unity/Quest/実ネットワーク検証ではない。

## 2026-12-17 Checkpoint・差分状態・イベント通信の統合

- F2リデューサーにJSON checkpoint save/restoreを追加。10,000操作イベント（grab 5,000 / release 5,000）を処理した状態をJSONから復元し、次のイベント後の件数・順序が連続実行と一致することを確認。履歴欠落フラグとdigestも復元する。
- 部品ごとの操作尾部は標準256件。`Session(..., f2_order_tail=N)` および `--f2-order-tail N` で変更可能。チェックポイントにも上限を保存。必要メモリは概ね部品数×上限に比例する。
- 熟練者state endpointに `scene-token-expert-view-delta/1` を追加。既知versionは差分、同versionは本体省略、未知/期限切れversionは全view再同期。version cacheは直近128件。ブラウザは差分適用とbase不一致時のsnapshot再要求を行う。
- 1,000 pose更新のlocalhost測定では、熟練者state pollはsnapshot 1件＋delta 1,000件。poll本文6,062,731 B、送信updateとpollの合計9,478,251 B。操作イベント/Unity実機やWANの測定ではない。
- Unity bridgeはposeのみを既定50ms間隔・最大64行単位で送信し、pose以外の重要イベントは即時flush対象とする。列順と連番を保ち、切断時にqueueから捨てない。Python receiverは1..128件のbatchを順次適用し、同一行の再送は冪等、同一sequenceの異なる内容は拒否する。
- Nodeによるブラウザinline JavaScript syntax check成功。Python全体テスト **530/530成功 (47.926秒)**。
- 進捗の暫定更新: Scene Token 90%、通信・リアルタイム性82%、初心者VR55%、熟練者支援65%、AI/音声/学習55%、開発全体69.4%（5項目の単純平均）。
- Unity Editor compile/PlayModeは未実施。Unity CLI未導入・Editorプロセス不在のため、Unity bridge C#のEditor検証、Quest、別端末は手動実行待ち。F2 reducer checkpoint復元は確認済みだが、Session全体のプロセス再起動・ライブUnity再接続は未確認。
- 次: capture内の他の全履歴走査を減らし、Unity Editorでbatch送信と支援往復を確認。checkpoint/resumeと差分受信に通信切断を注入する統合確認も残る。
- 詳細: `docs/system-integration-20261217.md`; 差分状態の計測値: `SceneTokenLogs/f2-incremental-20261217/benchmark-1000-diff-state-final.json`。


## Latest system integration status (2026-12-17)

See [system integration status](system-integration-status-20261217.md) for the completed session restart/checkpoint recovery, current Scene Token and Unity transport contents, 537-test result, provisional progress, and remaining Editor/Quest/two-device checks.


## Environment recovery update (2026-12-17)
See [Unity scene and Japanese ASR recovery](environment-recovery-20261217.md) for branch/scene inventory, the local ASR interface, verification and pending manual/environment steps.

### Latest update 2026-12-17: local ASR and Unity smoke fixture
See [system integration status](system-integration-status-20261217.md) and [environment recovery](environment-recovery-20261217.md). Local whisper.cpp small/CUDA was exercised end-to-end with a saved Japanese WAV; the utterance is represented in the token with speech provenance and timing. The separate integration scene compiles under pinned Unity 6000.0.58f2. Unity Test Runner remains blocked by missing Editor license. See the status document for the measured transcript/latency, test counts, current progress and user-side validation steps.

Verification update: Python **540/540 passed**; pinned Unity C# compile succeeded; Unity EditMode test execution is blocked by the missing Editor license (exit 198). Current development estimate is **77% provisional**; refer to the status report for category breakdown and outstanding device checks.

Latest voice-streaming follow-up: three-frame silence VAD, continuous-chunk ASR, pinned utterance source version, explicit PCM-sample versus observation-event clocks, and one-time local browser TTS for approved learner support are implemented. Python **541/541** and JavaScript syntax checks pass. Real microphone/browser output and Unity/Quest paths are still unverified. Detailed results and caveats: [system integration status](system-integration-status-20261217.md).

### Integration follow-up (2026-12-17)

Explicit keyed LAN mode and a unified session entry script are implemented. Separate learner/expert Python client processes passed bidirectional audio relay and access-control checks. Unity integration smoke scene now includes the AudioSource used for expert-to-learner packet playback; this C# path is implemented but PlayMode remains blocked by Editor licensing. Latest complete Python suite: **542/542 passed**. Provisional category estimates: Scene Token 95%, communications 91%, learner VR 62%, expert support 72%, AI/audio/learning 68%; equal-weight system mean **77.6%**. Follow [integration status](system-integration-status-20261217.md) for actual Scene Token fields, LAN startup, Unity configuration and remaining tests.

### Microphone and full-client integration follow-up (2026-12-17)

Unity learner microphone uplink is implemented as explicit opt-in: native microphone capture, ring-buffer read, resample/downmix to mono PCM16 at 16 kHz, sequenced 200 ms packets, local ASR flag and separate Unity observation-clock metadata. Server duplicate/gap handling, stale-version/expiry rejection, and a bounded single-AudioSource FIFO playback path are implemented. Live forecast is `scene-token-forecast/1`, evidence-linked and expert-only. Independent LAN client processes completed observe → direct support → support poll → attachment outcome in one Session, and orderly Session stop is asserted to terminate its integrated receiver child. Python suite: **545/545 passed**; Unity 6000.0.58f2 batch script compile has no C# errors. Unity EditMode/PlayMode remain blocked because batch mode lacks `com.unity.editor.headless` entitlement and exits 198 without results XML. The PowerShell launcher parsed but invocation is blocked by the host execution policy; it was not changed. Current estimates: **95 / 92 / 62 / 72 / 69 = 78.0%**. Unity mic and speaker behavior is compile-verified only; see [system integration status](system-integration-status-20261217.md) for setup and remaining device checks.

## 2026-12-17 工程DAG統合の更新

|開発タスク|状況|
|---|---|
|タスク1 任意姿勢支援|既存PC統合を維持。Unity座標での適用は実機待ち|
|タスク2 作業工程汎用化|PC統合済み範囲を拡張。Trial操作、DAG投影、forecast、Session復元がAssemblyDefinitionを共有|
|タスク3 Scene Token構成|作業定義のID/versionをSession保存し、Token・支援配送へ付与|
|タスク4〜12|今回の優先範囲外。次工程として継続|
|タスク13〜15|Unity/Quest/別端末が必要なため未検証|
|タスク16|保留|

今回の詳細と境界条件は [工程DAG統合記録](assembly-dag-workflow-integration-20261217.md) を参照。新しいpanel-kit開発定義は `docs/fixtures/assembly-panel-kit-dev-v1.json`。DAGの並行順序、取り外し・再試行、Session再開、誤取付から承認配送・取付結果までのPC試験を追加した。数値位置情報がない場合は支援配送をholdする。

全体進捗は82.6%から始めた。完了率は全テスト結果と他タスクの状態を確認してから更新し、Unity未検証を完了に含めない。



## 2026-12-17 作業工程DAG・panel-kit統合の検証結果

Python全体テスト **577/577成功（58.528秒）**。先行実行では既存プローブ2件が `pc_live_context.STEPS` の互換参照で失敗したため、解析用の読み取り互換を戻し、DAGを使う主処理はそのままに再実行して全件通過。対象回帰66件も成功し、`git diff --check` に問題なし。

PCで確認した共通処理：ドローン工程をAssemblyDefinitionベースのTrial操作へ移行、DAGによる開始可能工程・完了工程投影、逆順に付け外し、Sessionのarchive復元、live forecast target map、熟練者preview、支援候補とUnity配送。作業定義JSONをSessionに保存し、再開時に読み込み直す。保存版と異なるID/versionでの再開は拒否する。

panel-kitの確認ケースはbase-railの後にleft/right panelが並行可能、cross-braceは両panel後のみ可能。right-panelを先に取付、取り外し、archive復元後に再試行して完了。誤ったright-slotへのleft-panel取付は unexpected_mount として左スロットを案内。承認配送には panel-kit@dev-1 と install-left-panel を付けた。targetの実観測poseがないため配送statusは hold、位置/姿勢の数値案内なし。成功後の作業状態は attached_after_approval と記録。

実際のPC Token抜粋（sequence 22）：
```json
{
  "schema": "pc-support/1",
  "session_id": "panel-kit-report",
  "coordinate_frame": "simulated_workbench",
  "assembly_definition_ref": {"definition_id": "panel-kit", "version": "dev-1"},
  "attachments": {
    "base-rail": {"attached": true, "target_id": "rail-slot"},
    "right-panel": {"attached": true, "target_id": "right-slot"}
  },
  "assembly_progress": {
    "completed_phases": ["install-base-rail", "install-right-panel"],
    "ready_steps": [{"phase":"install-left-panel","part":"left-panel","mount":"left-slot"}],
    "blocked_steps": [{"phase":"install-cross-brace","missing_prerequisites":["install-left-panel"]}]
  }
}
```

現在の暫定見積もりは Scene Token 98%、通信 95%、初心者側 66%、熟練者側 81%、AI・音声・学習 79%、均等平均 **83.8%**。PC工程汎用化の基本経路が実装・検証された分を反映。Unity/Quest未実行のため実機完成には含めない。

次はタスク2の残条件（複数問題・工程中断など）の不足をコードと要件で整理し、タスク3のfield contractに反映後、タスク4〜6の既存Unity実装を静的に照合する。Unity Editor/Quest/実機座標・物理操作は未検証。比較実験・論文評価は保留。


### 再検証：依存工程の解除

【旧記録・後続修正により無効】当時はPrerequisite detachを物理cascadeとして扱っていた。この実装は観測していない下流部品のdetachを生成するため削除済み。現行仕様は [最新再開チェックポイント](RESUME-CURRENT-20261217.md) を参照。


## 2026-12-17: DAG observation semantics and receiver bridge

The earlier cascade detach was removed. Only the selected part gets a detach observation; downstream attachments remain observed while prerequisite-dependent phase validity is marked invalidated. Archive restore preserves this distinction. Reattaching prerequisites revalidates extant physical attachments without inventing operations.

The PC source now computes assembly_progress; the integrated token carries observed process states and derived DAG state separately in the base layer. Expert display and Unity JSON map the same versioned definition reference and progress. A receiver-only test confirms the DAG fields are recoverable from scene-token-integrated/1 without reading pc-support history. Multiple recent rejection observations are retained; the current event is primary for expert review.

See docs/scene-token-assembly-state-semantics-20261217.md and docs/assembly-dag-workflow-integration-20261217.md. Unity Editor/Quest are unavailable; C# DTO is statically updated but not compiled/run in Unity. Latest full-suite status is being refreshed.

Verification update: python -B -m unittest discover -s Tools/tests completed **580/580 passing** in 58.197 s after the physical/logical state fix, integrated-token mapping, Unity DTO mapping, concurrent rejection ordering, and matching regression updates. git diff --check and Python py_compile passed. Unity is not installed/on PATH and the workspace has no C# project or Unity assemblies, so Unity compilation/PlayMode remains unverified.

Current five-area estimate stays **83.8%** for now: this change closes a reliability contract and adds PC receiver coverage, but tasks 4–6 still have incomplete Unity runtime and support interaction work. Do not count the C# DTO as runtime-complete.

Additional static Unity integration review: PcReceiverView previously rejected any incoming Session ID change and the HTTP bridge ignored a new Session if its sequence restarted below the old sequence. It now clears the displayed object set on an active Session change, accepts the new snapshot sequence, exposes SessionId/assembly progress, and rejects snapshots from retired Session IDs. A Unity EditMode regression was added for session switch and stale-session replay. It was not run: Unity Editor is unavailable and this workspace contains no .csproj or UnityEngine assemblies. Python regression remains 580/580; C# remains static-only.

## Current restart pointer (2026-12-17)

Use [RESUME-CURRENT-20261217.md](RESUME-CURRENT-20261217.md) as the canonical checkpoint. Latest appended verification: 586/586 Python tests pass after voice-loss handling, ranked multi-issue support, receiver-journal replay CLI, and browser diagnostic sampling. The foreground browser measurement observed about 9.6 Hz for the short synthetic scenario; see the detailed visual report. Current provisional equal-weight estimate is 86.8% (98/98/71/84/83), not 90%. Unity Editor/Quest and sustained real-time audio remain unverified. Existing worktree changes are intentionally preserved.

## Current resume pointer (2026-12-18)

The current verified checkpoint and latest progress estimate are in [RESUME-CURRENT-20261217.md](RESUME-CURRENT-20261217.md). It records the 581/581 Python result, learner rotation guidance and C# compile smoke, forecast semantics, expert multi-issue browser rendering, current 85.6% provisional estimate, and Unity/Quest verification boundary. The master-list addendum is in [development-master-list-20261217.md](development-master-list-20261217.md).

Latest 2026-12-18 continuation details are appended at the end of that checkpoint: **588/588** tests pass, the reusable fixture exporter preserves provenance, and the provisional estimate is **86.8%**. See [the current visual report](progress-20261218.md).

Latest continuation addendum: action acknowledgements now carry the accepted token version to support sequential senders without a separate state GET. Full Python suite **589/589 passed**. A 100-action localhost synthetic trace had 50 ms median / 55 ms p95 inter-capture timing, plus one 44.7 s browser interruption outlier; the conservative progress estimate remains 86.8%, below 90%.

Additional PC audio feasibility: browser WebCodecs successfully Opus-encoded/decoded a synthetic 200 ms sample; 6,400 PCM16 bytes became 467 Opus bytes, with a 19-byte decoder configuration and 48 kHz/217.833 ms output. PCM16 remains active pending Unity/Quest protocol compatibility. Estimate is provisionally 87.0%; see `browser-opus-feasibility-20261218.json`.

Long-session update: PC live observation-frame cache now retains 256 seconds while the full append-only event archive remains available. A synthetic one-hour scenario reduced current traced heap from 19.92 MB to 1.86 MB, with identical archive size. Final suite: **592/592 passed**; see the current checkpoint and `session-sustainability-smoke-20261218.json`.

Beginner browser guidance is now version-bound and visually shows the approved part/mount correction (+2.5 cm X, -90° in the simulated sample), then clears after a newer observation. Screenshot and exact label are in `learner-guidance-browser-20261218.*`. Updated provisional overall estimate **87.4%** (98/98/73/84/84); Quest/Unity remains unverified.

