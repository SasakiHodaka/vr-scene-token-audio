# 2026-11-12 操作ログ解析と探索処理の遅延修正

## 対象と解析結果

実行中のUnity 6000.0.58f2のプロジェクトは `C:\Users\acd-pc67\Downloads\fusion-vr-training-2.0.6`。このリポジトリの旧試作とは別で、`Assets/Training/Scene/Drone Training Capture.unity` に追加された `Assets/SceneTokenResearchIntegration` が収録している。既存の未コミット変更・元シーン・SDKは保持した。

収録ディレクトリ `SceneTokenAssemblyCaptures/c4155f6a103c46b18c14b3f1d3195c67` と性能ディレクトリ `Logs/performance/2669f2a601604c5da96883f5dea11c28` を解析。いずれも `Application.persistentDataPath = C:\Users\acd-pc67\AppData\LocalLow\Photon\FusionTraining Unity6` の下。収録開始は2026-11-12 13:07:08 JST。セッション・clock IDが一致することを確認した。

- 検出・接続部品51、工程3、参加者1、接続失敗0。
- 元観測24件、CSV24行、送信フレーム24件。イベントID重複・連番欠損・形式間のイベント欠落なし。
- 初期スナップショット17件（取付14・工程3）。これを17回の実操作として数えない。
- その後は把持2、解放2、取付通知2、工程状態変化1。取付2件はLowerBodyとLegの相互参照であり、同じ接続の両側の通知と読める。独立した取付2回と断定しない。
- 記録時刻74.842秒でLowerBody把持、79.286秒で解放、81.163秒でLeg把持、86.991秒で解放、87.003〜87.004秒で両側の取付、87.418秒で工程Started・進捗0.03225806。
- 主体不明は20件。取付・工程通知には主体引数がないためunknownのまま保持する。把持・解放4件の主体は同じ参加者。
- 発話IDは24件ともunknown。頭部位置からの空間情報であり、音声波形や発話内容の収録を示さない。この収録だけでは対話と操作の関係は評価できない。

機械可読集計は [latency-analysis-2026-11-12.json](latency-analysis-2026-11-12.json)。再解析は `Tools/analyze_assembly_capture.py <収録ディレクトリ> <性能ディレクトリ>`。集計窓は今回のデータに合わせた生成前7〜10.5秒、生成後12〜94秒。元データは変更しない。

|指標|部品生成前|部品生成後|
|---|---:|---:|
|性能サンプル数|4|78|
|総フレーム数÷総区間秒数|50.86 FPS|4.73 FPS|
|最新CPU frameカウンタの中央値|20.10 ms|208.47 ms|
|最新GPU frameカウンタの中央値|2.47 ms|2.70 ms|
|観測できたGC割当÷対応フレーム数|約0.31 MB/frame|約2.85 MB/frame|

性能観測処理の区間合計中央値は0.233 ms、前回CSV書込時間の中央値は0.058 ms。CPU/GPUカウンタは各区間の最新値であり、区間平均や入力遅延ではない。生成前の窓は短く、同条件の無変更版との比較でもない。

元観測時刻から `RelationFrame.availableAt` までの中央値は0.248 ms、最大3.537 ms。ただし時刻は既にUnityコールバックが届いた後に採るため、入力待ち・コールバック前の診断ログ・全フレームの停止・Quest Link遅延・フレーム完成後の処理を含まない。ユーザーが感じる数秒の遅延をこの数字で否定しない。

## 原因候補の再現と修正

`DroneCaptureRuntimeBinder.Scan` は0.2秒ごとに全Componentを取得し、部品ごとに再び全Componentを走査して各取付点の親Componentを取得していた。生成後は操作イベントがない間も低FPSが持続している。51部品・204取付点・無関係な1500オブジェクトの独立Unity環境でも、旧探索だけで中央値182.5507 msを再現した。実収録の約208 ms/frameと整合する強い原因候補である。実収録のProfilerでこのメソッドの時間を直接計測した結果ではない。

修正は実際のドローンプロジェクトの既存モジュールへ反映した。

1. MonoBehaviourだけを取得し、型別分類を一度行う。各取付点の最寄りの部品所有者を一度だけ解決する。
2. 型判定とリフレクションのメンバー情報をキャッシュする。取得値は毎回読み、古いネットワーク状態を再利用しない。
3. 反復Console診断は `verboseDiagnostics` で必要時だけ有効にする。CSV・元観測のイベントと証跡、エラー、起動・接続状態の要約は維持する。イベントごとのファイルFlushも維持した。
4. Profilerマーカー `SceneToken.Capture.Scan` と、性能CSV末尾の `binder_scan_last_ms,binder_scans_completed,binder_scan_total_ms` を追加。末尾2項目はBinder生存中の累積回数・累積時間。
5. 無効化した部品は接続数から除外し、再有効化後も購読を維持・再接続する。

## 検証と保存場所

実行中Unityとの競合を避け、実モジュールのRuntimeと既存Testsを `C:\Users\acd-pc67\scene-token-performance-validation` にコピーして検証した。Fusion APIの型名を持つ模擬部品はこの検証環境だけに置いている。実Fusionプロジェクトに模擬部品を導入してはいけない。

- 同じ51部品・204取付点・1500無関係オブジェクトで、ウォームアップ2回後の15回中央値：旧182.5507 ms → 新0.6564 ms（約278倍、時間99.64%減）。これは探索単体の合成テストであり、実機FPSの測定値ではない。
- 変更前の比較テストはPlayMode 1/1成功。後付け取付点・二重購読防止・無効化／再有効化・その後の把持／解放の保存も確認。
- 修正後はUnity PlayMode 16/16、EditMode 2/2成功。XMLは検証プロジェクトの `Logs/baseline.xml`、`Logs/optimized-playmode.xml`、`Logs/optimized-editmode.xml`。ベンチマークの `allocated_bytes_per_scan=0` は使用ランタイムで有効な割当測定と確認できないため、改善の根拠として使わない。
- 性能CSVに3列を追加したため、既存テストの列数期待値も21→24へ更新した。初回回帰実行の1件の失敗はこの列数期待値で、更新後は全件成功。
- 元の4実装ファイルは `C:\Users\acd-pc67\SceneTokenBackups\2026-11-12-latency-before` に保存済み。
- このリポジトリには [修正差分](../Tools/patches/assembly-capture-latency.patch)、解析器、検証用fixture、[分離環境の再検証スクリプト](../Tools/Run-AssemblyCaptureTests.ps1) を保存。差分は既存モジュールへのパッチで、モジュール全体の配布物ではない。Fusionプロジェクトで適用する場合はまず `git apply --ignore-space-change --check <パッチ>`（既存ファイルの改行設定差を許容）。この環境では既に適用済みなので再適用しない。逆向きのcheckで実ファイルとの一致を確認済み。commit/pushは行っていない。

## 次回の実機確認

コードの再コンパイル後、同じDrone Training Captureを再生して部品を把持・解放・取付する。受信・CSV・全記録件数が一致すること、部品51／工程3の接続、性能CSVのFPS・探索時間・GC割当を確認する。探索が0.2秒周期でも、操作イベントの保存はコールバック到着時に行い、次の探索まで待たせない。

実機FPS回復と体感遅延の解消は未確認。まだ遅い場合は、新しいProfilerマーカーとCPU/GPU・実機側の時刻を用い、残るCPU処理とQuest Linkを切り分ける。ローカル修正・分離環境の回帰成功・Quest実機検証・研究効果は別の到達点として扱う。
