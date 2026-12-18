# 変更した関数だけをレビューする

リポジトリのルートで次を実行する。最初の2行はローカルAIを起動せずに計画だけを表示する。最後の行で指定ファイルの対象関数をOllamaに渡す。

~~~powershell
python -B Tools/plan_agent_reviews.py
python -B Tools/plan_agent_reviews.py Tools/scene_token_window_delta.py
python -B Tools/plan_agent_reviews.py Tools/scene_token_window_delta.py --run --limit 4
~~~

HEADと作業ツリーの差分に加えて未追跡のPythonファイルを調べる。ステージした変更も最終的な作業ファイルで判定する。関数とメソッドのデコレーターを含む定義全文が同じ場合は除外する。関数内の関数は外側を対象にする。symbols は送信対象のUTF-8バイト数。プロンプトと回答のトークン数は実行後の usage.json で確認する。

gaps は手作業で確認する。削除、定義順、import、クラス属性、重複名、サイズ超過などは自動レビューで網羅できない。変更前の実装、呼び出し元や依存モジュールもモデルには渡さない。Python以外の変更は一覧の対象外。終了コード0でも要確認項目は残る。

実行前に機密データがないことを確認する。1回の上限は既定4件。超過時は推論前に停止する。ログは SceneTokenLogs/agent-team 以下に保存し、[既存のレビュー環境](local-agent-team.md)のキャッシュと検証を利用する。コードは書き換えない。

## 新規ファイルの一括レビュー

未追跡で12,000バイト以下かつ対象定義が2件以上のファイルは review_scope が file となり、ファイル全体を1回でレビューする。その他は definitions で選択した定義を個別に確認する。--limit は依頼件数の上限。gaps は引き続き人が確認する。Tools/scene_token_columns.py の5定義を個別に依頼した試行では4応答で1,369トークンを記録し、残る1件は出力上限で打ち切られ計測外だった。修正後の一括試行は946トークン、再実行は0。指示文も変更したため分割の効果だけを示す比較ではない。打ち切りでもOllamaが返した件数は以後集計する。

VS Code の Plan changed reviews で計画、Review changed file で指定したファイルの実行、Check development and transport で開発・配送の関連テストを行う。コマンドラインで試験済み。画面操作は未確認。
