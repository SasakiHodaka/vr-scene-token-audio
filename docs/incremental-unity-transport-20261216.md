# 増分投影・統合通信・Unity接続の進捗（2026-12-16）

## 実装

- `Tools/incremental_observation_packet.py` は、既存 `ObservationTokenBuilder` を再利用して追加観測だけをcanonical packetへ反映する。既存の全履歴 `produce()` は参照実装として残した。
- `pc_support_loop.Session` は連番の新規イベントを増分packetへ適用してからTokenを生成する。送信経路を直列化し、再送と重複イベントを扱う。
- `Tools/benchmark_integrated_http_updates.py` は最終状態を全履歴再生と照合し、さらに各更新で熟練者ブラウザ相当の `/state` poll の要求・応答bodyも数える。
- `Tools/benchmark_integrated_update_frequency.py` は1/5/10/20 Hzでそれぞれ8更新を予定投入する。
- `SceneObservationRecorder` が記録後に観測行を通知するイベントと、`SceneTokenHttpBridge` によるUnity→Python観測POST、承認済み支援のpollを追加した。UnityとPythonが同一PC上にある場合のloopback接続を対象とする。

## 確認済みの結果

### 増分投影の一致・1,000更新

`docs/integrated-http-1000-update-incremental-final-20261216.json` に結果を保存した。1,000更新後のcanonical projectionは参照実装による全履歴再生と完全一致（`incremental_capture_matches_full_replay: true`）。

| 測定 | 結果 |
|---|---:|
| HTTP body合計（統合Token要求・応答） | 3,051,247 B |
| 送信から受信まで中央値 | 46.193 ms |
| 送信から受信までp95 | 63.132 ms |
| 観測投影中央値 | 0.712 ms |
| 増分packet更新中央値 | 約0.14 ms |
| Capture全体中央値 | 18.69 ms |
| F2履歴処理中央値 | 3.288 ms |
| HTTP往復中央値 | 24.214 ms |
| 独立受信器処理中央値 | 3.184 ms |

HTTP body量3,051,247 Bは従来応答形式を簡略ACKへ変更した後の更新経路の値であり、ブラウザ `/state` pollを含む総量ではない。改良前8,619,703 Bとの差64.6%は別途報告済みの比較値。

| 1,000更新条件 | HTTP body合計 | send中央値 | p95 | 読み方 |
|---|---:|---:|---:|---|
| A: 従来の全履歴処理＋従来応答 | 8,619,703 B | 61.136 ms | 93.041 ms | `integrated-http-1000-update-20261216.json` |
| B: 全履歴処理＋簡略ACK | 3,051,247 B | 61.042 ms | 93.496 ms | `integrated-http-1000-update-compact-ack-final-20261216.json` |
| C: 増分packet投影＋簡略ACK | 3,051,247 B | 46.193 ms | 63.132 ms | `integrated-http-1000-update-incremental-final-20261216.json` |

A→Bで64.6%減ったのはHTTP応答を簡略化した効果である。B→Cでbody量は変わらず、計測上のsend中央値・p95は短縮した。これは別々のベンチ実行であり、実ネットワークや長時間条件への一般化はしない。いずれの比較にも熟練者ブラウザの `/state` poll bodyは含まれない。

### 周期投入試験

`docs/integrated-update-frequency-20261216.json` に保存した。各周波数8件を投入し、全件処理された。

| 入力 | 処理 | 中央値 | p95 | 最大schedule lag | 期限超過数 | HTTP body |
|---:|---:|---:|---:|---:|---:|---:|
| 1 Hz | 8/8 | 23.131 ms | 31.929 ms | 32.275 ms | 0 | 37,944 B |
| 5 Hz | 8/8 | 26.611 ms | 30.945 ms | 31.519 ms | 0 | 37,944 B |
| 10 Hz | 8/8 | 25.552 ms | 52.403 ms | 52.776 ms | 0 | 37,944 B |
| 20 Hz | 8/8 | 26.034 ms | 31.619 ms | 32.175 ms | 0 | 37,944 B |

これは短い合成PC-workbench、localhost、同期スケジューラの試験であり、Unity・実ネットワーク・持続負荷の証明ではない。RSS（試験ごとの開始→終了）は1 Hz 34.8→35.6 MB、5 Hz 36.6→37.0 MB、10 Hz 38.1→38.4 MB、20 Hz 39.3→39.5 MB。試験を別Session/プロセス内でなく同じプロセスに順次作成したため、各開始RSSに前試験のメモリが残る可能性がある。

### 自動テスト

2026-12-16に `python -B -m unittest discover -s Tools/tests -p "test_*.py"` を実行し、**519件成功**。対象には増分packetとUnity loopback HTTP endpoint/pollの追加回帰テストを含む。

## 10,000更新試験

`docs/integrated-http-10000-update-incremental-20261216.json` に保存。synthetic PC workbench / localhost、10,000 move updates、開始から完了まで約40分。最後に参照実装によるfull-history replayと一致した（`incremental_capture_matches_full_replay: true`）。

| 指標 | 10,000更新 |
|---|---:|
| HTTP body合計（Token更新要求＋応答） | 31,521,891 B（31.52 MB） |
| 更新当たり平均 | 3,152 B |
| Snapshot | 7,804 B（1回） |
| Delta | 26,991,440 B（9,962回） |
| Checkpoint | 4,522,647 B（39回） |
| capture中央値 / p95 | 199.222 / 384.681 ms |
| packet projection中央値 / p95 | 6.035 / 11.769 ms |
| 増分packet reducer中央値 / p95 | 0.141 / 0.155 ms |
| F2合成中央値 / p95 | 33.690 / 67.504 ms |
| sender→receiver中央値 / p95 | 221.721 / 421.222 ms |
| 受信側route中央値 / p95 | 4.176 / 4.786 ms |
| RSS外部サンプル | 96,788,480〜262,942,720 B（約92.3〜250.7 MiB） |
| 最終sequence | 10,007 |

RSSは1秒間隔の外部サンプラーが対象PIDから採取した値（1,219標本）。HTTP値はupdate routeのみで、browser `/state` pollを含まない。ネットワーク障害注入・Unity runtimeは含まない。現状のpacket reducerは軽い一方、F2履歴合成中央値は10kで1k時の3.354 msから33.690 msへ増加している。これが次の増分化対象。

10k比較としては以前のA/B実測がないため、今回の10k結果だけで通信削減率を主張しない。A/B/Cの同規模測定は残課題。

## ブラウザ状態pollを含む1,000更新の総body

`docs/integrated-http-1000-update-system-traffic-20261216.json` は更新後に1,001回 `/state` をpollした結果を保存する。HTTP body合計は統合Token要求・応答3,051,247 B、poll要求・応答9,251,332 B、合計**12,302,579 B（12.30 MB）**。poll応答が9,151,551 Bで、合計の約75.2%を占めた。pollを加えたことで更新route単体値がシステム全体値ではないと確認できた。これは各更新後に同期pollする合成workbenchであり、実ブラウザの長時間運用通信量そのものではない。

この `/state` APIは表示projectionを含むため1回あたり大きい。次の改善は、長poll応答をブラウザへ返し続ける方式を、revision付き軽量応答 / 表示差分へ切り替えた同一条件比較。ただし受信側状態の再現性を保ってから削減を主張する。

## Unity接続の範囲

Python受信側に `/unity-observation` と `/unity-support-poll` を追加し、C#ブリッジはRecorder出力をHTTP送信し、承認済み支援を受け取ってsupport viewの入力ファイルへ渡す構成。現状は同一PC loopback専用の実装で、Questや別端末から到達できるLAN構成ではない。

Unity指定版6000.0.58f2でのC#コンパイル、Unity Editor実行、観測POST、支援poll、Quest実機は未確認。UnityライセンスやEditor lockを変更・回避していない。Unity Editorでプロジェクトを開ける状態になったら、指定版でcompileし、RecorderとSupportView参照およびloopback URLをInspectorに設定して同一PCで試す必要がある。

## 既知の制約・次の作業

- 投影packet reducerの更新は増分化したが、PC capture内の行検証、F2履歴要約、fingerprintなどはまだ全履歴依存であり、全経路をO(1)化したとはいえない。
- 1,000更新の統合HTTP測定と1/5/10/20 Hz試験は合成localhost条件。実ネットワーク、ブラウザpoll込み持続測定、通信障害注入は未実施。
- Unity接続はプロトコル/C#コードの実装まで。Unity Editorでのコンパイル・動作確認は未実施。
- 10,000更新はaggregate測定まで完了したが、1,000更新単位のtime-bucketが未保存。次の優先作業はF2・全履歴処理の増分化、軽量 `/state` の同一条件比較、長時間state/history/speech/support fidelityと通信異常の検証、Unity同一PCでの手動実行確認。
