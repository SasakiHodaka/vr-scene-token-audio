# 目的別履歴取得の開発試験

22件のGroq評価は既存経路のまま継続。合成バッチでいう全情報は、発話時点より前の種別ごとの直近2件を母集団とする全項目である。Unity由来は直近1件/種別、補足合成にはこの件数制限を設定していない。履歴全体を用いる下記オフライン検証は、Groqの全情報条件と区別して記録する。

## 既存照会からの追加取得

新規の `compare_scene_token_history_retrieval.py` は、現在のGroq評価ランナーから独立して動く。保管済み観測を同じ時点で照会し、固定時間、固定件数、対象部品の履歴、既存World Modelの照会が参照した観測を比較する。追加分は既存の増分形式で符号化し、同じ境界で元観測と一致することを検査する。参照用の必須IDは採点だけに使い、World Modelの照会には質問と時点だけを渡す。World Modelの推定値は監査欄に保存し、復元した観測とは区別する。

| 合成開発ケース | 固定1秒 | 固定2件 | 対象部品履歴 | World Model照会 |
|---|---:|---:|---:|---:|
| 再取付 | 0/2 | 0/2 | 2/2 | 2/2 |
| 前提完了後の次工程 | 1/3 | 1/3 | — | 3/3 |
| 発話の対象関係 | 1/1 | 0/1 | — | 1/1 |
| 関係の撤回記録 | 1/1 | 0/1 | — | 1/1 |

再取付では対象部品履歴が4観測・追加1,886 B、取付・取外しイベントの取得が3観測・1,503 B、World Model照会が2観測・1,095 Bで、いずれも2/2の根拠を保持した。次工程では固定2件の追加986 Bで保持1/3、World Model照会は追加1,454 Bで3/3。情報量が増える場合も根拠保持を先に判定する。累積量は共通ベースと増分のJSONサイズの合計で、上りリクエスト・通信ヘッダー・圧縮は含まない。実測値は合成開発ケースのオフライン結果で、実モデル精度は未計測。

関係には対象発話、有効期限、境界での状態を付ける。別発話の関係は現在の発話の候補に入れず、撤回や期限切れの記録は監査に残す。観測ギャップ後の履歴照会は判定不能を返す。今回のソースは開発事例として使用し、独立した評価用の収録は別に管理する。生成区間と送信周期はこの試験では変更せず、履歴選択だけを比較する。

```powershell
$g = 'docs/fixtures/semantic-grounding-v2'
$h = 'docs/fixtures/semantic-operation-history-v1'
$o = 'SceneTokenLogs/restart-preflight-20261207'
python -B Tools/compare_scene_token_history_retrieval.py "$g/observations.jsonl" "$g/retrieval-development-requests.json" "$o/history-relations-replay.json" --config "$g/config.json"
python -B Tools/compare_scene_token_history_retrieval.py "$h/observations.jsonl" "$h/retrieval-development-requests.json" "$o/history-rework-replay.json"
```

## Groqペルソナ物理試験の準備

分離済みFusionプロジェクトとUnity 6000.0.58f2の実行ファイルを確認した。既存ログを採点器に再入力し、Unityの物理結果から8回中4回の取付成功と4件のやり直し成功を再現した。SDKの観測では同一工程の `not_started` から `started` への遷移を確認し、複数工程の完遂は確認できていない。初心者の接続知識を無効にし、可視部品から一手選ぶ試行設定を追加した。熟練者は既存経路の受信質問から確認・助言を選び、取付結果と工程状態はUnity応答・観測ログで採点する。

下の手順では、Groq Freeのキーを[接続手順](groq-free-semantic-pilot-20261206.md)のセキュア入力で設定し、意味理解バッチと同じ台帳を指定する。最初の物理試験は既存バッチの完了後に別出力先で実行する。

```powershell
$unity = 'C:/Program Files/Unity/Hub/Editor/6000.0.58f2/Editor/Unity.exe'
$clone = 'SceneTokenLogs/semantic-persona-20261206/FusionClone'
python -B Tools/run_fusion_persona_session.py $unity $clone 'SceneTokenLogs/groq-persona-smoke' --persona 'docs/fixtures/fusion-persona-groq-smoke.json' --model-url 'https://api.groq.com/openai/v1/chat/completions' --model 'openai/gpt-oss-120b' --groq-free-ledger 'SceneTokenLogs/groq-free-pilot-20261206/free-usage.sqlite' --groq-wait
```
