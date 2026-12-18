# 2026-12-14 開発実行管理と研究の並列試行

## 開始点と保護範囲

GitHubからmainを取得。HEAD 68e66f5、origin/main 76566e7、双方に固有のコミットは5件と14件。開始時のgit statusは追跡変更34件、未追跡54項目。既存差分を維持した。変更前保存版は %USERPROFILE%/SceneTokenBackups/research-20261214-134211-707341。通常収録用のFusionの観測アダプターと研究版には空白行末を無視して140追加・4削除の差がある。Fusionへ反映していない。Questは使用していない。

## 独立キューを使う

Windowsの同じ利用者で初期化と実行を行う。毎回別のバッチ名を選ぶ。Ollamaを起動しておく。常駐登録は行わない。

~~~powershell
Set-Location %USERPROFILE%/vr-scene-token-audio
python -B Tools/local_agent_team.py doctor
python -B Tools/agent_queue.py demo demo04
& ./Tools/Start-AgentQueue.ps1 -Batch demo04 -Jobs 2
python -B Tools/agent_queue.py status demo04
~~~

VS Codeの Initialize research queue、Run queue、Inspect queue、Run fixed PC pilot は前面実行用。独立起動には上のスクリプトを使う。PowerShellの制限がある場合、許可された端末で python -B Tools/agent_queue.py run demo04 --jobs 2 も使える。

~~~powershell
python -B Tools/agent_queue.py init research03 docs/parallel-review.json
& ./Tools/Start-AgentQueue.ps1 -Batch research03 -Jobs 2 -WatchSeconds 1800
python -B Tools/agent_queue.py status research03
Get-Content SceneTokenLogs/queues/research03/handoff.json -Encoding UTF8
~~~

上の例は情報構成、配送、熟練者表示、先読みの4レビュー。各 owner 名のフォルダーの result/status.json と必要な場合は proposal.diff、tree の差分を確認する。各レビューを受理する場合に限り次の対応する行を実行する。

~~~powershell
python -B Tools/agent_queue.py approve research03 information
python -B Tools/agent_queue.py approve research03 transport
python -B Tools/agent_queue.py approve research03 expert
python -B Tools/agent_queue.py approve research03 forecast
python -B Tools/agent_queue.py release research03 integration
~~~

標準難度の review はQwen3、propose はQwen2.5-Coderによる提案後にQwen3でレビューする。expert は親の判断待ち。release はローカルAIへの再割当を許す。after は先に宣言した全依存が done になるまで止める。実研究の pending_human は検査済み候補で、approve はレビュー受理のみ。親がコードを取り込む場合は別途編集・試験し、新しいソースで別バッチを作る。依存関係は完了順だけを管理し、上流の提案を自動合成しない。

SQLiteの queue.db が正本。ワーカーのない間に承認した場合は同じ run を再実行する。処理中に停止した場合は20分のリース失効後に同じバッチの run で再取得できる。--watch 1800 は最大1800秒の待機を設定する。実行中の推論には個別のタイムアウトがある。失敗時は新しい領域で最大1回再試行。上限で failed となり依存先は待機する。再開時は status で handoff.json を再出力できる。人や別の親AIが仕様・owner・エラー・承認履歴を確認できる。上限到達を検知して別の親モデルへ自動交代する処理はない。

初期化では指定したPythonファイルの現在内容だけを専用Gitリポジトリへ保存し、試行ごとにdetached worktreeを作る。親のGit履歴や未コミット状態を変更しない。OSのセキュリティ境界ではない。モデルにシェル実行権限を渡さず、候補のコンパイル、元ハッシュ、許可ファイル、差分、レビュー結果を検査する。実験データや鍵を指定しない。合成課題は固定構文木と照合する。任意の生成コードを自動実行しない。試行後の領域は調査用に保持する。

既存のAiderとOpenCodeは SceneTokenLogs/multi-ai-pilot-20261213 の合成試験環境で使われた。旧dispatch.pyは依存を含む依頼を拒否し、隔離設定・MCPブリッジの検証コピーに依存する。今回の永続化、再試行、割り当ては標準ライブラリ、Git、既存ランナーで対応できたため、新しいOSSや常駐サービスは導入していない。

## 検証と利用量

- smoke01は異なるWindowsアカウントでのGit所有者エラーで停止。安全設定は緩和していない。同一アカウントのsmoke02と起動スクリプトによるlaunch03は起動元プロセス終了後も2件を並行処理し、両方の完了後に3件目を処理した。3件すべて初回成功。Codexセッション自体を停止する試験や本物の利用上限到達は行っていない。
- review-final は4件のローカルレビューを確認して受理し、統合レビューを解放して受理した。実装を自動統合した記録ではない。統合レビュー後に入力ハッシュ固定を追加して再試験した。
- 利用量は各バッチの handoff.json に記録。task_pass_rate は応答がそのモデルに帰属できた試行のうち候補検証を通過した割合。採用率や人による品質評価ではない。API費用0はローカル推論のみ。Codex契約費や電力は別。

### A〜D の予備比較

固定3課題は加算、乗算、減算の演算子修正。合成課題の正解を作成済みの同じ親が実施しており盲検ではない。結果は SceneTokenLogs/parallel-1214/bench と queues/bench01。Aは親が直接回答、Bは親がローカルキューに割当。両者とも同じ構文木照合。Bの実ワーカーは16.33秒。観測時間は親スレッドの計測境界間であり、子の利用量や費用を合算した値ではない。

|条件|検査|修正|観測時間|親入力のうちキャッシュ済み|親出力|短期枠変化|長期枠変化|
|---|---|---|---|---|---|---|---|
|A Codex|3/3|0|14.92秒|240,512 / 241,621|385|+2ポイント|0ポイント|
|B Codex＋ローカル|3/3|0|26.07秒|243,200 / 244,582|185|+3ポイント|+1ポイント|
|C 外部2種類併用|未実施|—|—|—|—|—|—|
|D 外部とローカル併用|未実施|—|—|—|—|—|—|

集計窓の変化は他の処理も含み得る。単一試行のためBで枠を節約できたとは結論しない。Bのローカル推論は実装249、レビュー578トークン。親の金額換算は不明。python -B Tools/codex_usage_snapshot.py で現在の記録を取得し、次回 --since に前回のtimestampを指定する。読み取り不能、リセット時は不明扱い。

[Gemini形式](https://ai.google.dev/api/generate-content) と [Claude形式](https://platform.claude.com/docs/en/api/messages/create) は [合成課題交換用](../Tools/agent_exchange.py) の入出力と模擬応答検査のみ。例は python -B Tools/agent_exchange.py gemini sum と --response response.json。Claudeはモデル名指定前の下書き。研究ファイルを指定できず、通信・課金機能はない。提供元の認証、実モデル応答、外部AIの費用と継続性は未検証。外部への研究情報送信と有料利用は承認を得てから検討する。

## 研究の共通条件と再現

[固定比較を実行する](../Tools/run_parallel_pilot.py) コマンドは python -B Tools/run_parallel_pilot.py。自動操作23観測と設定のSHA-256、観測順、発行条件を固定する。元ログや正解を書き換えない。通信は同じ発行方式の受信アーカイブ完全一致、3Dは根拠と一致する既知の座標、予測は判断時点までに確定した履歴のみを使用する。研究用Unityは別実行。今回のPython関連74件、研究用Unity EditMode 70件とPlayMode 25件が成功。Quest実機、通常収録用Unity、独立映像注釈、実作業者の効果は対象外。

- A・B [情報構成と配送量内訳](transport-study.md)。観測は変えず、受信側で再生成できた状態だけ省略。3間隔×6条件。既定送信は従来通り。時間は送信準備から応答までで、VR表示までの遅延を表さない。
- C [熟練者の確認画面](expert-replay-3d.md)。検証済みの受信記録が入力。AIの確認候補は観測された操作を選ぶだけで、正誤判断や作業指示は行わない。
- D [時系列の予測試験](forecast-pilot.md)。固定入力が短く、正例不足。結果は汎化性能を示さない。
- E [開発環境](local-agent-team.md) と上記キュー。統合出力は [固定比較結果](../SceneTokenLogs/integrated-20261214-135121-465011/summary.json)。PC再生用の反復実験であり、自動的に評価指標や実装を変更する最適化処理は行わない。
