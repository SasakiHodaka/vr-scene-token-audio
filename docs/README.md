# 研究資料と再開先

2026-12-14時点の資料一覧。実装や研究ログは移動・削除していない。

## まず読む

1. [RESUME](RESUME.md) — 現在地と次に行うこと。作業再開時の入口。
2. [研究システム総合監査](research-system-audit.md) — 実装範囲、測定結果、制約。
3. [修士研究チェックリスト](masters-checklist.md) — 15マイルストーン、191項目、27件を確認済み。
4. [再開時の点検・優先順位](research-status-20261214.md) — Git、テスト、プロジェクト境界、短期タスク。

## 研究本体

- 情報構成の小規模PC試験 — [手順・評価定義](pc-rework-protocol.json)、[試験参照値](pc-rework-answers.json)、[結果](../SceneTokenLogs/composition-20261214-140948-454617/results.json)。参照値はシミュレーターが生成したもので独立注釈ではない。
- 通信量の内訳と状態再生成 — [報告](transport-study.md)。
- イベントの短時間集約 — [報告](event-bursts-20261214.md)。
- 熟練者向けのオフライン3Dリプレイ — [操作手順](expert-replay-3d.md)。
- 先読み評価 — [評価範囲](forecast-pilot.md)。
- システムの操作・実験・開発環境 — [総合ガイド](current-system-guide.md)。
- PC上の統合比較 — [結果](../SceneTokenLogs/integrated-20261214-140950-433276/summary.json)。

## 開発・実験記録

- [並列開発の記録](parallel-development-20261214.md)
- [ローカルAIの操作](local-agent-team.md)
- [変更関数のレビュー](agent-review-plan.md)
- [Quest 3検証フェーズ](quest3-validation-phase.md)
- [評価登録簿](research-evaluation-register.md)
- [従来の224行研究タスク台帳](research-task-ledger-20261208.csv)

191項目の修士チェックリストと224行の従来台帳は管理単位が異なる。互いに置き換えない。M4〜M15の156項目は依頼文に明細がなかったため、指定件数を満たす作業案として作成した。完了率の測定値ではない。

## データの置き場所

- 固定自動操作入力 — `../SceneTokenLogs/unity-observation-automation-v1-final/`
- 通信比較・統合出力 — `../SceneTokenLogs/`
- PC作業台の5試行 — `../SceneTokenLogs/composition-20261214-140948-454617/`
- AIレビューと利用量 — `../SceneTokenLogs/agent-team/` と `../SceneTokenLogs/queues/`
- ローカル復旧チェックポイント — `%USERPROFILE%/SceneTokenBackups/LATEST-vr-scene-token-audio.txt`

実験用Fusionプロジェクトと研究用Unityプロジェクトは分離されている。最新の研究変更は実験用プロジェクトへ自動反映されていない。Questと二端末の評価は保留中。
