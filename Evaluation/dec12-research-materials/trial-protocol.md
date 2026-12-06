# Quest・別PC・対人試験の実施票

## 採点の範囲

主要な採点対象は工程・操作・発話と対象関係・時刻・根拠・受信欠落。位置、方向、距離は、照会が要求する場合に採点する。遮蔽・音量調整・音響伝搬・反射・残響の採点や操作は今回の実機試験の条件に含めない。既存SDKが遮蔽データを出力しても元収録は保存する。

## 収録前

対象工程と部品、照会、採点条件を収録前に固定する。保存済みログから抽出したIDは候補。実機画面と対応づけて、ドローン本体・訓練用オブジェクト・取付先を区別する。実機SDKが取外しを提供しない場合は「実行不可」と記録する。

| 記録する項目 | 記入内容 |
|---|---|
| 試行ID・セッションID | 新規セッションのJSONLと録画を対応付ける |
| 対象 | SDK工程ID／作業名、部品ID／名称、取付先ID／実際の位置 |
| 観察者 | 仮名ID。映像を先に見て独立に注釈する |
| 照合点 | 操作、映像内時刻、Unity側の時刻・連番。Unity値は事後に割り当てる |
| 記録範囲 | 試行前後の接続状態、SDK完了表示、発話の音声・手動マーカー、欠測や操作不可 |

人を対象に録画・録音する試行は、所属先の手続きと参加者への説明・同意が整った条件で実施する。仮名IDと録画・音声をアクセス管理された場所で扱い、発表時に示せる範囲を事前に伝える。

## 実機の順序

1. **通常組立。** Quest Linkで接続し、Fusionプロジェクトの `Assets/Training/Scene/Drone Training Capture.unity` をPlayする。実行中の `SceneTokenAssemblyCapture` で `showManualMarkers` を有効にする。新しい `observations.jsonl` の場所を控え、録画を開始し、通常どおり組み立て、SDK完了通知を確認する。最後に `Finish observation recording` を押す。
2. **接続状態。** 別セッションで、未取付の一部品を取付・取外し・再取付する。期待値は「累計1→1→2件」「現在1→0→1個」。未完了で停止する場合は、その時点の状態も残す。複数部品・異なる順序・誤った取付は別の試行IDで扱う。
3. **複合照会。** 発話を録音し、協力者が `Speech start / end` を操作する。明示試行は発話より前に `Declare/update speech target part` と `Declare/update speech target` で部品・工程を入力する。曖昧試行は新しい発話IDで対象を入力しない。把持部品と発話対象が異なるケースや、対象を変更・撤回するケースは独立した照会にする。対象の手動登録を自動推定の成功として数えない。
4. **独立注釈。** まず映像・現場観察から時点ごとの値と根拠、曖昧な場合の保留を書き、後からSDK通知と対応付ける。実操作対SDK通知とSDK通知対Tokenの一致を別々に採点する。

## 評価の実行

リポジトリのルートで、入力に新規ログ・独立注釈、出力に新しいパスを指定する。

```powershell
python -X utf8 -B Tools/compare_live_judgment.py $log $basicReport --task $sdkProcessId
python -X utf8 -B Tools/compare_compound_judgment.py $log $compoundLabels $compoundReport
python -X utf8 -B Tools/compare_attachment_representations.py $log $attachmentReport --annotations $attachmentLabels
python -X utf8 -B Tools/compare_scene_token_ablation.py $log $ablationLabels $ablationReport
```

接続状態の注釈例

```json
{"provenance":"独立観察者IDと映像の照合点","part":"確定した対象部品ID","expected":{"12":{"attached":true,"target_id":"確認済み取付先ID"},"15":{"attached":false,"target_id":null}}}
```

複合照会のラベルは `provenance`（出典）、`cases` に `id`、`at`、`request`、受信条件ごとの `expected` を記載する。保留が正解なら `{}`。Q7〜Q10の部品一覧は実機で確認できた範囲だけを記載し、必要部品の範囲が完全と確認できた場合にだけ `complete` を真にする。

## 別PCと測定

両PCに共有シークレット `SCENE_TOKEN_PREVIEW_SECRET` を設定する。HTTPSのサーバー証明書は接続名に対応させ、接続元にCAを指定する。

```powershell
# スナップショット表示。熟練者PCが受信
python -X utf8 -B Tools/scene_token_live_preview.py serve --listen $expertIp --cert $expertCert --key $expertKey
# Unityホストから逐次送信
python -X utf8 -B Tools/scene_token_live_preview.py publish $log --config docs/fixtures/unity-observation-v1/live-config-template.json --follow --server $expertOrigin --ca $ca

# 目的別照会。Unityホストが送信側の生成サーバーを起動
python -X utf8 -B Tools/scene_token_live_preview.py serve --listen $hostIp --cert $hostCert --key $hostKey --source-log $log
# 熟練者PC
python -X utf8 -B Tools/scene_token_composition_client.py $hostOrigin $requests --ca $ca --coverage full
python -X utf8 -B Tools/scene_token_composition_client.py $hostOrigin $requests --ca $ca --coverage latest
```

照会の変更、版の更新、元根拠の取得、再照会でのキャッシュ再利用、最新のみの独立検証保留を記録する。`requests` が複数バッチの配列であれば同一プロセス内のキャッシュ比較ができる。切断時と再接続後は、見えている版と保留理由を記録する。欠落模擬と実際の中断は別集計にする。

通信評価は、まずクライアントが記録する要求・応答本文サイズに追加根拠の要求・応答を加え、試行ごとに合計する。実ネットワーク総量を主張する場合は同じ試行のパケットを別計測する。往復時間と、Unity観測から熟練者画面が更新されるまでの時間は分ける。後者は共通時計の誤差を明示するか、両画面を同じ録画時計で記録する。新規の測定値が得られない場合は未測定と記す。

## 作業支援の対人比較

| 条件 | 提示 |
|---|---|
| 支援なし | 共通の組立シーンで作業を収録。追加のUI・リング・矢印は出さない |
| 既存研究 | Fussell・Setlock・Kraut（CHI 2003）のシーンカメラと音声を共通のVR組立に対応させ、固定作業台映像と双方向音声で熟練者が指導する。導入・実測は未実施 |
| 提案手法 | 同じシーンで目的別Scene Tokenの結果に応じて案内または確認を提示 |

一試行ごとにPlayを終了し、次の条件を選んでシーンを最初からロードする。初期配置、作業手順、完了条件と収録手順を確認し、試行と録画の識別子を記録する。全条件で完了率、完了時間、誤操作数を揃える。支援がある条件では提示内容・提示時刻と後続操作も記録する。参加者間の条件順を入れ替え、反復による慣れを記録する。C1〜C6・除去・代替の比較は収録後の内部評価に用いる。

作業・役割・段階の影響は「同じ照会を割り当てて必要精度を比較する条件」と「参加者自身が照会を選ぶ条件」を分離する。予備試行の人数とデータから検出したい効果量、変動、欠測を見積もって本試験の人数を決める。集計の単位は独立した参加者または試行とし、同一ログの時点を独立サンプルとして扱わない。候補用の主観チェックでは個別の発話・照会も記録する。

## まとめて評価・計測する

通常組立のログには事前に決めた工程IDを指定する。注釈を用意できた試行では対応オプションを追加する。未指定の注釈を使う評価はマニフェストで待機扱いになる。

```powershell
python -X utf8 -B Tools/run_quest_research_trial.py evaluate $log $out --task $sdkProcessId
python -X utf8 -B Tools/run_quest_research_trial.py evaluate $log $out2 --task $sdkProcessId --compound $compoundLabels --attachment $attachmentLabels --ablation $ablationLabels
```

両方の画面を同じ映像に入れ、観測イベントが識別できるフレームと同じ根拠が初めて熟練者画面に現れたフレームを記録する。映像の注釈には次のようにイベントIDと共通録画のフレーム番号を含める。

```json
[{"event_id":"実測のイベントID","clock":"shared-recording","fps":60,"observed_frame":120,"displayed_frame":147}]
```

JSONLに保存したクライアント出力と映像注釈を集計する。

```powershell
python -X utf8 -B Tools/run_quest_research_trial.py network $transferJsonl --display $displayAnnotations
```

集計はHTTP本文と往復時間を出す。フレーム差による表示時間は別に出し、ネットワーク総量や異なる端末時計の引き算とは区別する。


## RQ3で収録時に追加する観察欄

参加者ID（仮名）、試行ID、場面ID、作業種類、担当役割、習熟度の根拠、作業段階、照会モード（自由選択／指定）、照会文またはQ番号、対象時点・時間範囲、必要精度、要求根拠、受信条件を記録する。自由選択では、最初に確認したい問いとその理由を回答の提示前に記録する。固定照会では、回答に必要だと考える精度と根拠を、表示されたTokenから正解を知る前に記録する。指定した属性や想定シナリオと、参加者が実際に選んだ要求を別欄にする。

## 収録前後の確認と証拠の区分

前回の保存実機セッションIDは `d3f735a78b154bfc9dac91d5aa6b4d49`。新規ログの収録前に、今回の試行ID、対象工程、録画の場所、対象部品と取付先を決める。通常組立、再取付、発話試行は別セッションとして記録する。

```powershell
$previous = 'd3f735a78b154bfc9dac91d5aa6b4d49'
python -X utf8 -B Tools/run_quest_research_trial.py inspect $log --different-from $previous
python -X utf8 -B Tools/run_quest_research_trial.py evaluate $log $out --task $sdkProcessId --evidence-kind new-quest --different-from $previous
```

`inspect` はセッションID・終了状態・操作数・工程ID・発話マーカー・関係マーカーを表示する。SDKが出す実行区分だけで、Questの人手操作を証明しない。新規実機の出典は録画・独立観察と試行情報を照合して記載する。普段の保存再生には `--evidence-kind saved-quest`、合成評価には `synthetic` を指定する。対人評価の記録は同一ログの回帰比較と別に保存する。

### 独立注釈に必要な区別

| 状態 | 記録する事実 |
|---|---|
| 未観測 | 該当対象に対する根拠となる観測がない |
| 不明 | 観測はあるが対象や状態を確定できない |
| 該当なし | 照会が事前定義上その場面に適用されない |
| 矛盾 | 複数の証拠が異なる結論を支持する |

映像で見えた値・判定状態を先に記入し、JSONLのイベントIDは後から紐付ける。現行復元器には複数の保留理由を一つの状態にまとめる経路もあるので、独立注釈と出力理由を別欄に残す。

### 評価に渡す入力

- 通常組立は指定したSDK工程IDでQ1〜Q6を固定再実行する。
- 接続試行は独立に指定した部品・取付先・時点を `--attachment` に渡す。開始時未取付の部品なら、期待系列は「現在個数 1→0→1、取付累計 1→1→2」。SDKで取外せない場合はその結果を記録する。
- 発話試行は `--compound` に独立ラベルを渡す。明示対象と曖昧な対象を異なる発話IDにし、明示例では発話マーカー前に部品・工程を登録。可能なら把持物と対象が違う場面、発話後に工程状態が変わる場面も記録する。実音声は映像に保存し、手動関係を自動認識と扱わない。
- `--ablation` は同じ観測、独立した期待値、受信条件のラベルを入力に、構成除去と根拠確認を実行する。元根拠の比較には対応する観測IDを後から付す。対象になる観測がない試行は適用外または未検証とし、結果を補わない。

参加者が選ぶ照会はTokenを開く前に記録する。作業種類、役割、経験の根拠、段階、対象時点、必要精度・根拠、受信条件を別欄に置く。判断結果、時間、聞き返し、実際に確認した根拠は、提示後に記録する。

## 復元の保留理由と概要用の集計

状態照会の `observation_status` は、`unobserved`（根拠となる観測なし）、`unknown`（観測あり・値は不明）、`not_applicable`（適用外と明示された工程、または取外し済み部品の取付先照会）、`conflict`（接続先と異なる取外し通知で矛盾）の区別を返す。矛盾時は2件の元観測を根拠として保持する。既存の呼出側は従来の `status` を使える。古いTokenに矛盾の診断が保存されていない場合は、不明のまま表示する。過去の矛盾を復元するには元JSONLからTokenを再生成する。

`evaluate` の出力先には `manifest.json`、各評価器のレポートと標準出力、概要に転記できる `overview.md` が出る。概要表は方式・受信条件ごとの判定件数を載せ、接続状態の独立注釈との照合は別集計とする。SDKログとTokenの一致を人の実操作との一致として書かない。発話を含まないログでは、対象関係を要求する照会の実機検証は未実施として残す。
