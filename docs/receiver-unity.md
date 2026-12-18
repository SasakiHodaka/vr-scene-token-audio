## 保存したUnity自動操作の全32部品を再生する

python -X utf8 -B Tools/replay_placement.py SceneTokenLogs/placement-32 --delay 0.1

出力先は新規フォルダーのみ。再実行時は別名を使い、表示側の Path をその中の live.json にする。既定の入力は SceneTokenLogs/offline-research-20261208/unity-seed-11/unity/observations.jsonl。元記録はGit対象外。実機や人の操作ではない。

32部品分の回転更新がそろうたびに最新座標と回転・取付を送信した。工程不明1件を含む全観測は妥当とみなさず、部品に限定した投影。人物や工程は含まない。57フレームの全1824件で投影と受信ファイルの部品ID・位置・回転・取付表現が一致し、要求応答合計1,077,758 B。実際に姿勢が変化したIDは4件。取付イベント8件のうち同一部品の複数取付先は最新1件に集約され、最終7 IDの取付となる。全接続関係の復元と区別する。

Unityでは初回と最終の2ファイルを適用し、終端の全32部品について位置差0.0001未満、回転差0.1度未満、取付済み7件の名称を検査。全57フレームの画面表示、物理接続、実形状の対応、画面遅延は未測定。

# 独立受信から PC の Unity 画面へ

`python -B Tools/pc_receiver.py --unity-out SceneTokenLogs/receiver-unity.json` に `pc_support_loop.capture` の JSON Lines または `pc-delivery/1` を標準入力で送る。受信に成功した完全スナップショットを一時ファイルから原子的に置換する。書き込み失敗時は受信版も進めない。対象フォルダは事前に作る。

Unity Editor の GameObject → Scene Token → PC Receiver View で表示コンポーネントを追加し、カメラと照明のある PC シーンで再生する。Path を受信ファイルに合わせる。Meshes に ID と実メッシュの prefab を対応付けるとその形状を使用し、未登録 ID は小さな立方体の代替形状となる。Hierarchy 名に mesh prefab または proxy と取付先を表示する。位置のある任意 ID を生成・更新し、消えた ID は削除する。姿勢の観測がない場合は単位回転。取付状態のない場合は unattached/unknown と表示し、未取付と未観測を区別しない。スナップショットはローカル座標として表示するため送信座標系と Unity シーンを合わせる。

同一試行の sequence が進んだ版のみ適用し、別試行は拒否する。新しい試行はコンポーネントを再生成して開始する。ファイルはローカル連携用であり認証や改ざん防止はない。メッシュ未設定時の表示は実物形状ではない。

`Tools/Run-UnityTests.ps1` は実際に Python の capture → 独立受信プロセス → 原子的ファイル → Unity の Apply を EditMode 試験で確認する。実録フレームが `SceneTokenLogs/placement-32` にある場合、32 ID の2フレームと最終7取付も確認する。2026-12-16 にブラウザー試験を有効にした再実行は EditMode 72/72、PlayMode 27/27 成功。直前の実行はブラウザー試験の hold 待ちで1件失敗し、同条件の再実行では再現しなかった。原因は未確定。旧 XML/log は `Logs/receiver-backup-20261216-142346`、失敗時の結果は `Logs/receiver-failure-backup-20261216-142807` に保存した。
