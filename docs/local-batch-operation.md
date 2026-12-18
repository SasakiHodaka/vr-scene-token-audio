# 2026-12-15　ローカル委譲の中断記録

現在の研究進捗は84/191、優先19/31。研究の最新結果は [第4段階](pc-phase4-results.md)。点検前の12月15日分にはagent-team・queuesの開発用status.jsonが0件。研究用推論と自動試験は開発委譲に数えていない。点検前の実タスク用キューは12件中11件レビュー、1件説明文の提案。これだけではCodexの消費原因や削減率は確定できない。

## 保存時点

- 既定Medium。agent_queue.pyに指定したテストモジュールによる候補検査と再試行時の失敗理由の引き渡しを追加。lean_cycle.pyに計画選択と結果集約、Start-AgentQueue.ps1に独立バッチ起動を追加。基本のキュー・利用量試験8件成功。
- SceneTokenLogs/queues/quality1215 と quality1215b は実装修正2件が失敗。指示範囲を絞った quality1215c は別プロセスで28.78秒。Qwen2.5-Coderの2候補ともQwen3一次レビューと候補単体試験に合格。音声レビュー1件はキャッシュ。固定PC比較は本体での試験。候補適用後の試験ではない。
- 作業停止時、3件ともpending_human。候補は未適用。clock は Tools/pc_support_loop.py の capture に有限時刻検査を入れる。math のimportのみ準備済み。score は Tools/e1_pc.py の score で真偽値と数値を区別する。両候補の差分整合性を再確認済み。
- 音声レビューの「残留なし」は誤り。ASRを途中で無効にして停止すると Voice.clips に音声が残る再現テストが失敗。次は Tools/pc_voice.py で無効化時に対象話者の未完クリップを破棄する。
- 本体の新規回帰試験は現状3件失敗。再開時は上記2候補の適用判断と音声修正後、Tools/testsで python -B -m unittest test_local_score test_local_clock test_pc_context test_pc_support_loop test_agent_queue test_lean_cycle を実行し、統合後の固定PC比較・Unity試験を再確認する。前回の157件成功は追加試験前の記録。
- 外部AIは未使用。Copilotの起動用ファイルはあるがgh認証確認は成功せず、契約・課金条件も未確定。利用量の5時間枠差分は取得不能。75〜80%削減は未実証。

## 一括運用

承認した計画をdocsに置き、PowerShellで .\Tools\Start-AgentQueue.ps1 -Batch 新しい英数字ID -Plan local-quality.json を実行。例の計画は今回の未適用状態専用。直接実行は python -B Tools/lean_cycle.py --run 新しい英数字ID --plan local-quality.json 。既存IDは再使用しない。候補試験は別一時フォルダーでPythonを実行し、OSレベルの隔離は行わない。信頼できるローカルの対象とテストだけに使う。

終了後にbrief.json、候補差分、未解決だけを一括確認する。自動適用・外部送信は行わない。今回の起動確認は非表示の別プロセスによる同等コマンド。PowerShellランチャーは構文確認のみ。Codex終了後の継続は未実証。
