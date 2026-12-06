# 指示対象・観測根拠・SDK工程境界の検証

2026-12-06 JST、Windows、Python 3.14.5、Unity 6000.0.58f2。既存研究リポジトリの作業ツリーと分離Fusionコピーを使用。結果は `SceneTokenLogs/semantic-linkage-20261206/`。第1回Questの人手収録と映像注釈は未取得。

## 指示対象の構成

既存4件のUnity回帰を維持し、合成条件に非把持部品、明示名、複数候補、撤回、過去の部品、位置・向き・作業方法・失敗理由・工程、未知の言い換え、名指しと関係の矛盾、観測ギャップを追加した。15発話の意図・対象・選択した根拠・2件の工程リンクの正解は設計ファイルで独立して宣言。姿勢、操作結果の原因、作業方法の実際の説明は、この試行では発話意図の採点まで。

発話終了までに観測された発話–部品および発話–工程の明示関係をスナップショットとして保持する。部品への明示参照は把持部品への推定より優先する。参照の競合・撤回や、共有知識で認識できる明示名との矛盾は保留する。発話後に遅れて到着した文字起こしで、後の観測を発話中の根拠にしない。

| 条件 | 意図一致 | 対象候補の正答 | 適切な保留 | 情報不足の保留 | 誤った候補 |
|---|---:|---:|---:|---:|---:|
| 文字起こし | 14/15 | 0 | 8 | 7 | 0 |
| 作業文脈＋共有マニュアル | 14/15 | 6 | 8 | 1 | 0 |
| 同条件から観測関係を除去 | 14/15 | 4 | 5 | 2 | 4 |
| 作業文脈あり・共有マニュアルなし | 14/15 | 3 | 7 | 4 | 1 |

作業文脈ありの未知表現1件は保留。観測関係を落とすと、非把持部品への参照、明示名との矛盾、撤回、複数参照が識別できなくなる。マニュアルなしの誤候補1件は、明示名と観測された参照の矛盾を検出できなかったケース。集計はルールベースの合成評価であり、実機または実AIモデルの精度は未測定。

## World Modelからの目的別投影

既存の観測リデューサー、配送投影、Receiverを再利用した。発話対象の照会では発話と対象関係・工程の必要範囲を選び、同じ時点の全情報87,819 Bから5,903 Bの投影で、把持していないクリップを観測根拠付きで復元した。合成の後続工程は、時点1で blocked、前提完了後の時点3で eligible_candidate、観測ギャップ後の時点14で unavailable。候補を観測済みの工程開始に書き換えない。取得範囲の根拠を確認できない既知回答は保留に変える。

## SDK工程の境界

順次取付目標に任意の `sdk_goal_phase_ids` を追加した。現在の工程が操作可能な状態か、異なる前工程がSDK上で `Succeeded` になったかをSDK応答から判定する。未知・無効・未完了なら新しい対象の把持前に停止し、理由を記録する。既存の同一工程内の目標ループと初心者・熟練者間の確認・助言を維持する。

分離コピーの実Unityで、最初の取付失敗から再操作で目標1件を完了した。次の Parts Quiz は `ReadyToStart` だったが、前の Drone Assembly が `Started` のため、2件目の把持・取付は実行されなかった。1,270観測、8 Tokenを完全復元。通過側は模擬SDK応答で確認済み。異なる実SDK工程をまたいで完遂する試験は未実施。

## 実モデルと実機

実モデルの接続設定は未取得。Chat Completions互換URL（ローカル例 `http://127.0.0.1:11434/v1/chat/completions`）、提供元のモデルID・版、必要時の環境変数 `SCENE_TOKEN_MODEL_API_KEY` が必要。キーをコマンド引数に入れず、ログに保存しない。入力は下記の合成観測から開始する。`--temperature` は省略時に提供元既定値を使う。設定する場合は提供元が対応する値を指定する。比較JSONには入力選択条件、意図・対象・工程、観測IDと必要根拠の保持、モデルが拒否された理由、入出力・バイト数・時間を含む。

ローカルの模擬HTTP応答で接続確認を含む29呼び出しを実行し、架空の対象・観測IDを含む13応答を拒否した。Python回帰は282件通過。以前のUnity自動操作4問は作業文脈ありで4件とも対象を復元した。

Quest 3は [既存収録手順](quest3-validation-phase.md) で自由組立を先に採る。映像と音声を照合して、把持と発話対象の一致・不一致、姿勢や過去の操作が必要だった発話、評価用に再現した行動を区別する。別端末を用いる段階では同手順の受信PCのIP、TLS証明書・CA、共有シークレットが必要。

```powershell
$f = 'docs/fixtures/semantic-grounding-v2'
$out = 'SceneTokenLogs/semantic-linkage-reproduction'
New-Item -ItemType Directory -Path $out
python -B Tools/evaluate_scene_token_semantics.py "$f/observations.jsonl" "$f/design.json" "$out/rules.json" --knowledge "$f/knowledge.json"
python -B Tools/scene_token_world_state.py "$f/observations.jsonl" "$f/config.json" "$out/world.json" --requests "$f/world-requests.json" --knowledge "$f/knowledge.json"
python -B Tools/scene_token_model_http.py --url $modelUrl --model $modelId --probe
python -B Tools/evaluate_scene_token_semantics.py "$f/observations.jsonl" "$f/design.json" "$out/model.json" --knowledge "$f/knowledge.json" --model-url $modelUrl --model $modelId --probe
python -B -m unittest discover -s Tools/tests -q
```

Unity試験設定は出力フォルダーの `sdk-gated-profile.json`。起動は `python -B Tools/run_fusion_persona_session.py <Unity.exe> <分離Fusionコピー> <新規出力先> --persona <設定JSON>`。SDK側IDは各環境の観測応答に合わせる。
