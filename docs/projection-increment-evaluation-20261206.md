# 不足情報の追加取得と構成評価

2026-12-06 JST。Windows、Python 3.14.5、リポジトリHEAD `68bf959` とローカル変更。出力は `SceneTokenLogs/projection-increment-20261206/`。既存の観測・採点条件とPhase 1〜10のロードマップを使用。新規Quest収録は未取得。

## 同じ観測版の不足分を取得

受信者、照会時点、配送範囲ごとに既受信の状態・関係・観測イベント・根拠を管理する。送信側は既受信フィールドから元の投影を再構成し、ダイジェストが合う場合に不足項目のみ返す。受信時に既存セル・観測ID・連番との衝突、未来のイベント、結果ダイジェストを確認する。古い版や範囲の違いは409で保留し、新しい時点で基本投影を取得し直す。追加取得不能時は必要なフィールドが揃わず、既存情報で足りる照会だけに回答する。根拠にアクセスできない場合は回答を保留する。

既存12件は全情報・投影全体の再取得・不足分取得のいずれも10回答・適切な保留2件・誤答0。投影全体の再取得93,859 Bから不足分29,799 Bへ減少（要求と応答の合計、追加要求各7回、共通の初回44,997 B）。一方、9反復のローカル総処理中央値は5.65 msから9.86 msへ増加した。受信者ごとの版確認、差分生成・マージ、ダイジェスト計算を含む。全方式を一括計測したPython割り当てピークは441,021 Bから429,925 Bで、単独の受信プロセスRSSとは異なる。

既存HTTPプレビューの認証付き `/composition/projection` で、`fields` を指定して基本投影を取得する。追加時は `fields`、`held`、`base`、応答に含まれる `version` を送る。実際のHTTPで基本投影から操作履歴を追加し、根拠付き三操作を復元、古いダイジェストを409で拒否した。別時点のキャッシュを再利用する経路、共有カタログの版変更時のオンライン再同期、過去区間のオンライン再取得は今後の実装。

## 遠隔比較

同一PCのループバックHTTPで、同じ12件・観測・設定を5方式で実行。生ログと全情報Tokenは受信者別の未送信範囲のみを転送し、過去照会では受信済み範囲を再利用。SQLiteはサーバー側に索引を作り、照会の結果と根拠IDを返し、同じ照会の再利用を認めた。Token方式は受信側に結果を計算できる観測を保持する。SQLiteの結果キャッシュでは未照会の問いに通信断中は回答できない。結果の保持範囲が異なるため、本文量だけで方式の優劣は決めない。

| 方式 | 要求回数 | 非圧縮の要求＋応答 B | gzipの要求＋応答 B |
|---|---:|---:|---:|
| SQLite遠隔照会 | 11 | 4,647 | 3,597 |
| 生ログ取得 | 4 | 34,388 | 3,918 |
| 全情報Token | 4 | 160,432 | 8,198 |
| 投影全体の再取得 | 12 | 140,039 | 17,867 |
| 不足分だけ取得 | 12 | 75,430 | 12,587 |

全方式10回答・適切な保留2件。非圧縮の不足分方式は再取得方式より46.1%小さいが、gzip後は全情報Tokenより4,389 B大きい。索引構築・Token生成、送信側処理、回線往復、受信側構成・照会、全体時間は `http*.json` に保存。各圧縮条件1試行で処理時間の順位は暫定。SQLiteの永続更新負荷、通信断、別端末、長時間試験は未測定。

## 情報除去と未知条件

元の87問は完全構成87/87。関係のみ除去では発話対象・担当の4件と、工程依存を使う関連性の2件が保留。時刻のみ除去では鮮度や発話・操作時刻を問う16件、根拠のみ除去では出所を問う11件が保留した。関係＋時刻65/87、関係＋根拠70/87、時刻＋根拠60/87で、誤断定はいずれも0件。単独除去の影響はこの設問では組合せで相殺されなかった。状態を削っても完全イベントから再構成できる条件と、時刻・関係・根拠がなく保留すべき条件を分ける。用途別件数、照会、対象、有無の理由、実際の値を `ablation/report.json` に保存した。

`docs/fixtures/unity-observation-v1/panel-holdout/` に配電盤組立の合成条件を追加。異なる対象、並行把持、複数前提、曖昧な対象指定、取外し・再取付、観測欠落を含む。正解は照会ファイルに人が記述し、送信側から分離した。SQLite・全情報・不足分取得は各7回答・適切な保留2件・誤答0。Unity物理や人の作業の再現性は測定していない。

## 時間構成・World Model・ペルソナ

- 10区間の自己完結状態に工程観測・取付・取外し時の自己完結を追加するオプションを実装した。保存71区間では31,410,717 Bから31,411,082 B。次の自己完結が存在する70通りの単一区間欠落に対し、再同期まで平均5.50から5.27区間、最大はいずれも10区間。終端1通りには次の自己完結区間がない。観測周期と発行周期は固定し、自己完結区間の選択だけを変えた。
- World Modelの事実層には既存の観測リデューサー・状態・関係・時系列を使う。静的知識には版と内容ハッシュを使い、次工程は `scene_token_work_forecast.forecast` が工程依存・鮮度・根拠から候補を返す。Scene Tokenはこの状態・根拠を受信者へ運ぶ投影。次工程の候補を観測された状態遷移として保存しない。
- Fusionペルソナに既定無効の `retry_limit` を追加した。UnityのRelease応答が明示的に失敗、部品と取付点が可視・空き、受信した助言が再操作に必要な内容を持つときだけ、調整して再試行する。対象は先行発話に結び付いた自己申告として届ける。模擬セッションの回帰試験で失敗後の再把持・修正・解放を確認。新機能の実Unity・実機試験、人間行動に合わせた調整は未実施。

## 次に必要な実機・モデル設定

Quest 3の自由組立を先に収録し、発話・取付失敗・再操作は必要時の追加試行で補う。既存の統合解析と独立映像照合を用いてPhase 3の変更を決める。別PCでは既存手順の受信アドレス、TLS証明書とCA、共有試験シークレットを使用する。`--delta-checkpoint 10 --checkpoint-on-work-events` でイベント時の自己完結を追加できる。

実モデル試験には利用者が指定するChat Completions互換URLとモデルID・版、必要なら環境変数 `SCENE_TOKEN_MODEL_API_KEY`、外部送信が許可された試験入力が必要。接続後は `python -B Tools/scene_token_question_projection.py <観測JSONL> <新規出力JSON> --model-url <URL> --model <ID>` を使い、同じ入力でモデル指定なしの規則ベースも実行する。現時点の実AI評価は未実施。

## 再現コマンド

```powershell
$out = 'SceneTokenLogs/projection-increment-reproduction'
$fixture = 'docs/fixtures/unity-observation-v1'
$log = 'SceneTokenLogs/unity-observation-automation-v1-final/source-observations.jsonl'
New-Item -ItemType Directory -Path $out
python -B Tools/compare_dynamic_scene_queries.py $log "$fixture/automation-config.json" "$fixture/dynamic-purpose-requests.json" "$out/dynamic.json"
python -B Tools/compare_remote_scene_queries.py $log "$fixture/automation-config.json" "$fixture/dynamic-purpose-requests.json" "$out/http.json"
python -B Tools/compare_remote_scene_queries.py $log "$fixture/automation-config.json" "$fixture/dynamic-purpose-requests.json" "$out/http-gzip.json" --gzip
python -B Tools/run_information_ablation.py docs/fixtures/information-ablation-v1/suite.json "$out/ablation" --repeats 5 --combine no_relations+no_time --combine no_relations+no_evidence --combine no_time+no_evidence
python -B Tools/compare_scene_token_delivery.py SceneTokenLogs/phase2-plus-20261206/received.jsonl "$out/work-checkpoints.json" --checkpoint 10 --checkpoint-on-work-events
python -B -m unittest discover -s Tools/tests -q
```
