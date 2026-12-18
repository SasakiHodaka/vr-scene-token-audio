# ローカルAI開発環境

リポジトリのルートで実行する。Python 3.14.5 と起動済みの Ollama、qwen2.5-coder:7b と qwen3:4b で検証した。追加のPythonパッケージは不要。VS Code では「タスクの実行」で Scene Token を検索する。入力パスには / を使う。

~~~powershell
python -B Tools/local_agent_team.py doctor
python -B Tools/local_agent_team.py smoke
python -B Tools/local_agent_team.py review Tools/compare_preview_http.py Tools/tests/test_compare_preview_http.py --jobs 2
python -B Tools/local_agent_team.py propose Tools/compare_preview_http.py --goal "Add a concise docstring to the measure function"
python -B Tools/local_agent_team.py verify RUN_ID/1
python -B -m unittest discover -s Tools/tests -p test_local_agent_team.py
~~~

## 作業手順

1. Codexまたは開発者が目的を小さく分け、正解条件と対象テストを先に決める。機密情報、鍵、収録データを含むファイルや依頼文は指定しない。対象は Tools 直下か Tools/tests 直下の英数字と下線の Python ファイルで12,000バイト以下。ファイル全体と依頼文がローカルの 127.0.0.1:11434 に渡る。外部APIへの切り替えはない。
2. review はレビューのみ。propose は各ファイルにつき1か所の置換を実装担当が提案し、構文解析後にレビュー担当が変更内容と変更後のコードを確認する。複数ファイルに同じ依頼を出す場合だけまとめて指定する。既定は直列。--jobs 2 は独立ファイルを最大2件並行で要求する。モデル推論の並列度はOllama側に依存する。
3. 表示された SceneTokenLogs/agent-team/ 配下の実行IDを確認する。summary.json が一覧、番号別の status.json がモデル回答、実行秒数、トークン数、元ファイルのSHA-256を記録する。models.json はモデル識別用。ログにはコード断片が含まれるためローカルで管理する。
4. failed は処理失敗、revise は再検討。終了コード0の pending_human も未承認。verify の RUN_ID/1 を実際の実行IDと番号に置き換えると、元ファイルと差分の整合性を確認して表示する。元が変更済みなら再提案する。ログ自体の悪意ある改変への保証はない。
5. 統括担当が差分を読み、目的とテストを照合する。採用部分だけを別途編集して対象テストを実行する。生成コードの自動実行、適用、コミット、pushは行わない。複数ファイルの依存やUnity統合は統括担当が検証する。

## 2026-12-14 の検証

合成加算関数の修正を固定文字列で検査し、実装とレビューの両モデルが応答。HTTP比較ツールとテストの2件並行レビューも完了。実コードのクラス説明文追加ではコメントやクラス外の文字列をレビュー担当が見逃したため両提案を棄却した。構文適合やAIによる承認だけでは意味上の正しさを保証できない。通常の提案には合成試験の固定正解チェックは適用されない。VS Codeの画面操作は未検証。

## 2026-12-14 トークン節約と提案検証

局所的な依頼は VS Code の Scene Token - Review definition または次のコマンドで実行する。

~~~powershell
python -B Tools/local_agent_team.py review Tools/compare_preview_http.py --symbol CountedStream --goal "Review CountedStream for byte counting errors"
python -B Tools/local_agent_team.py review Tools/scene_token_live_preview.py --symbol endpoint --fresh
python -B Tools/local_agent_team.py propose Tools/compare_preview_http.py --symbol CountedStream --docstring
~~~

- --symbol は関数、クラス、Class.method を指定する。500,000バイトまでのPythonファイルからデコレーターを含む12,000バイト以下の定義を抽出する。呼び出し元や他の定義は省かれるため、連携の確認は別途行う。選択外の変更は拒否する。元ファイルのSHA-256は全体で照合する。
- --docstring ではモデルが文章だけを返し、ランナーが複数行の定義の先頭に挿入する。挿入した文字列を取り除いて構文木が一致することを確認する。全候補を実行せずコンパイルし、レビューとverifyを行う。説明内容の妥当性は人が確認する。
- モデルのダイジェストと依頼内容、送信範囲、出力形式、設定を含むリクエストのハッシュで応答を再利用する。対象外の行だけ変わった場合も部分レビューは再利用される。再評価は --fresh を付ける。smoke は常に両モデルへ問い合わせる。キャッシュは SceneTokenLogs/agent-team/cache に残り、自動失効しない。コード断片を含むためログ同様に扱う。
- usage.json の input_tokens と output_tokens は記録できた応答の使用量。応答取得前の失敗や形式エラーは集計外。reused_tokens は再利用した過去の入出力合計。現在の実消費に加算しない。

上記 CountedStream の質問を同一設定で実測。全体は入力1,148・出力77、クラス限定は入力208・出力82、同じ限定依頼の再実行は両方0。記録は 20261214-132455-420793、20261214-132456-839348、20261214-132457-965097。単一例でレビュー品質の同等性は未確認。endpoint の部分レビューで構文エラーの誤指摘があったためコンパイル結果をモデルに伝えるよう変更。再試行では指摘なし。提案の自動適用は引き続き無効。

[Git変更箇所のレビュー計画](agent-review-plan.md)を追加。形式エラーや出力上限に達した応答でも、取得済みのトークン数は集計する。応答のない通信障害は計測外。

## 2026-12-14 親の利用枠を抑える運用

親は仕様と採否を担当し、通常の委譲には [定義単位のタスク一覧](lean-review.json) を使う。依頼ごとにファイル、symbol、goalを指定し、外部送信しない。既定例は集計関数の説明文提案と復元・予測の部分レビュー。ローカルモデルが提案・一次確認を行い、Pythonが固定PC比較を実行する。承認前の提案は元ファイルに反映されず、比較対象は現在の作業版。Unityは従来の回帰手順を併用する。

~~~powershell
Set-Location %USERPROFILE%/vr-scene-token-audio
$id = 'lean-' + (Get-Date -Format yyyyMMdd-HHmmss-fff)
Start-Process -FilePath (Get-Command python.exe).Source -ArgumentList '-B','Tools/lean_cycle.py','--run',$id -WorkingDirectory (Get-Location).Path -WindowStyle Hidden -RedirectStandardOutput "SceneTokenLogs/$id.log" -RedirectStandardError "SceneTokenLogs/$id-error.log"
# 処理終了後だけ読む
Get-Content "SceneTokenLogs/queues/$id/brief.json"
~~~

VS Codeの Local delegated cycle は同じ処理の前面起動。毎回新しいIDを指定する。古いバッチは agent_queue.py status や run から確認・再開する。タスク完了時に停止し、待機だけの時間を開発実績に含めない。通常の親への報告は brief.json の変更・検査結果・未解決事項に絞る。詳細が必要な場合のみ handoff.json を開く。

Codex内で python -B Tools/codex_usage_snapshot.py の timestamp を開始点に記録し、次の判断時に python -B Tools/lean_cycle.py --since 2026-12-14T04:54:35.088Z の日時をその値に置き換える。同じスレッドのログのみ使用する。毎回の通信を伴う監視は行わない。5時間枠の15、30、60、120分の累積目標は6.25、12.5、25、50ポイント。理想は5、10、20、40ポイント。初期残量が50未満なら残量÷2を1時間の上限にする。期限から60秒以内に測定がなければ未判定。枠の更新や欠損をゼロ扱いしない。local_only は親の作業を控える目安で、Codexサービスへの強制制限はない。アカウントの他の処理も消費に含まれ得る。配分比率は計画値で、実績と区別する。
