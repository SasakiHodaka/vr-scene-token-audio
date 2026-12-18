# 2026-12-13 Scene Tokenの通信比較

保存済みのUnityドローン観測と合成配電盤を使い、正解、照会、入力を固定して再評価した。集計は `SceneTokenLogs/offline-research-20261213/summary.json`、送信周期比較は `SceneTokenLogs/offline-research-20261213-schedule.json`。

## 結果

- gzip条件では5方式ともドローン12/12、配電盤9/9。ドローンの生観測転送は3,918 B、SQLiteによる目的別取得は3,597 B、全量Tokenは8,198 B。SQLiteの実行時間中央値は164.88 ms、生観測転送は49.21 ms。表示までの遅延は未測定。
- 87問の情報除去試験では、状態スナップショットを省いても87/87で、投影量は237,135 Bから139,246 Bになった。イベントを省くと75/87、時刻を省くと71/87だった。投影サイズと通信本文量は別の測定値。
- ドローン観測で生成周期を250 msに固定し、送信周期を250 msから500 msへ延ばすと、gzip本文は2,361 Bから1,934 B、操作イベントの最大送信待ちは249 msから499 msになった。比較した全条件で生成区間を復元できた。待ちは再生時のスケジュール計算値で、ネットワークや描画を含まない。

## 次の比較条件

同じ観測を入力に、全量転送、固定周期、操作・工程イベントの即時送信と姿勢の周期送信を比較する。操作と工程を時刻・部品IDで照合し、部品姿勢の誤差、欠落、本文量、受信画面までの遅延を測る。先読みは工程遷移ルールを基準とし、独立試行の収録後にイベント列による予測を比較する。

開発ではSuperpowersのデバッグ・検証とAgent Skillsの仕様・計測を使う。Autoresearchの反復では入力と評価条件を固定する。熟練者Web画面はGStackの設計レビュー、VercelのUI指針、Playwright MCPの操作試験を使う。Blender Skillsは追加部品の形状・Unityへの書き出し確認、Remotion Skillsは試行の説明動画に適用する。

## 再現

```powershell
python -B Tools/run_offline_research_evaluation.py SceneTokenLogs/offline-research-reproduction --drone-observations SceneTokenLogs/unity-observation-automation-v1-final/source-observations.jsonl
python -B Tools/run_research_milestone_comparison.py SceneTokenLogs/unity-observation-automation-v1-final/source-observations.jsonl SceneTokenLogs/schedule-reproduction.json
```
