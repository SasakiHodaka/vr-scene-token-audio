# Codex研究ランナー

## 実行

- 模擬遷移: `python Tools/research_runner.py --dry-run`
- 利用枠とモデルのみ照会: `python Tools/research_runner.py --check`
- 保存済み状態から再開: `python Tools/research_runner.py --resume`
- 新しい実行: `python Tools/research_runner.py`

既存のChatGPTログインがあるCodexホームを使用。Windowsでは USERPROFILE\.codex を既定値とし、隔離環境での動作時は `--home` で指定。資格情報をコピー・表示しない。認証ホームの読み書き権限がない場合は停止する。

## 動作

app-serverのinitialize後にmodel/listとaccount/rateLimits/readの両方が成功しなければ、タスクは始めない。実行状態は `SceneTokenLogs/research-runner-state.json` に原子的に保存し、turn/completed後にタスクを完了扱いにする。割当段階は残量が増えたとき前段に戻さない。35%でAstra、10%以下または週間残量0で停止。5時間上限もある。リセット時は記録を更新するが、完了項目を初期化して新しいタスクを自動開始しない。

タスクは `Tools/research_tasks.json` に明示した3件だけ。各ターンは読み取り専用サンドボックスで、許可を自動回避しない。これは安全な研究分析と計画を連続実行する最小版。TASKS.mdの任意項目を実装・Unity試験まで無人で変更する機能ではない。コード変更を伴う作業には人の承認を含む運用が必要。

再開時にcurrent_taskが残っていれば重複実行せず未解決として記録し次項目に進む。通知が完了扱いを証明しない中断タスクを再試行しない。実使用モデルがturnに含まれない場合は要求モデルのみ保存する。最終報告と各回答は `SceneTokenLogs/runner-<開始時刻>/` に保存。

## 検証範囲

13件の模擬・単体試験でしきい値、週間不足、状態永続化、異常中断、期間リセット、未完タスク重複防止、タスク一覧を確認。実モデルによる短いAstra→Luna→Astraターンと同一thread resumeは別途成功済み。現在の要求コードでは実使用モデル欄が空だった。全タスクの長時間自動消化は未検証。
