# Unity観測取得からScene Token復元・音声利用への接続

## 一工程のScene Token作業支援

実操作プロジェクトの `Drone Training Capture` で、既存のUnity観測からPythonが閉じた1秒区間を逐次生成する。構成で選んだTokenを直列化して支援判断に渡す。判断側の入力は、そのTokenと同じ収録用に明示確認した工程・部品・取付先の作業知識。Unityの表示側は判断結果、記録セッションと時計、カメラ配置を参照する。矢印やマーカーの座標にはTokenの座標を使う。

1. `Tools/Install-UnityObservationCapture.ps1` で実操作プロジェクトへ導入する。停止中のUnityで `Scene Token → Trial → No support` または `Proposed support` を選び、Quest Linkで共通の `Drone Training Capture.unity` をPlayする。Game画面右上の「実験記録」で今回の条件を確認し、「ログのパスをコピー」で `observations.jsonl` のパスを取得する。既定は支援なし。次の条件は一度停止してから選ぶ。
2. 最初の候補は基板取付。作業シーンの工程、部品、正しい取付先の対応が確認できたら、[作業知識ひな形](fixtures/unity-observation-v1/work-support-knowledge.example.json) に今回のセッションIDと対応を保存する。保存ログのFusion IDは今回の物体だと確認できた場合に使用する。
3. マーカー欄で `Phase / part used by phase` の実IDを入力して `Declare/update phase part` を押す。該当部品が未取付であることを観察してから `Record verified unattached state for phase part` を押す。この状態と関係は明示登録として保存される。工程開始・完了、取付操作はSDK観測を使う。
4. 提案手法ではリポジトリのルートから同一PCでワーカーを実行する。視点カメラに `MainCamera` タグがある状態で案内を確認する。支援なしではワーカーを起動せず、共通収録を行う。両条件とも作業・工程・部品・取付先の位置を同じ収録処理で取得する。手動の評価用関係・状態を取得する場合は両条件で手順を揃える。

```powershell
python -X utf8 -B Tools/scene_token_work_support.py follow $log $knowledge --composition C6
```

対象が一致し、工程が開始済みで部品の未取付、部品と取付先の新しい位置を確認できれば、工程と部品のラベル、両位置のリング、取付先への矢印を表示する。対象不明・矛盾・位置欠落などでは確認表示に切り替わる。取付後は矢印を停止し、工程完了はSDK通知から表示する。配信が止まった場合は古い案内を消す。正常終了でセッション内のワーカーマーカーを解除する。

同じ収録フォルダーにPythonの `support-events-<worker_id>.jsonl` とUnityの `support-presentations.jsonl` が残る。前者は判断時のToken・選択構成・根拠と後続のToken・操作を記録し、後者は実際に表示・消去した内容とUnity収録時計上の時刻を記録する。共通のセッションID、時計ID、支援IDを照合し、提示以前のイベントを除いた分析用JSONLを出力できる。

両条件の観測行と再構成したTokenのメタ情報に `support_condition` を保持する。値は `none` または `proposed`。支援なしのセッションでは、残存する案内ファイルがあってもUnityは表示せず、Pythonもライブ支援を開始しない。過去の条件欄がないログも従来どおり再生できる。

```powershell
python -X utf8 -B Tools/scene_token_work_support.py export $supportEvents $presentations $dataset
python -X utf8 -B Tools/scene_token_work_support.py compare $log $knowledge $labels $report
```

比較では同じ照会と知識を用いてC1〜C6と単独除去を実行し、判断結果、注釈照合、根拠、Token JSON容量、構成投影から判断までのローカル処理時間を出力する。録画から付けた注釈と合成ラベルにはそれぞれ出典を記録する。別PC通信、ヘッドセット内の表示位置、実際の作業効果はQuest試行で確認する。

## 熟練者のPCから指導する

### 共通収録からまとめて起動する

提案手法の収録を開始した後、`run_scene_token_session.py` に今回の観測JSONLと作業知識を渡すと、認識・熟練者支援・認証付き画面を管理できる。終了マーカーまで受け取ったら支援記録を閉じ、実行単位でログと終了状態を保存する。別PCを使う場合は `--listen $unityHostIp --cert $serverCertificate --key $serverKey` を付ける。実モデルを使う場合は `--model-url $modelUrl --model $modelId` を付け、必要な認証は環境変数に設定する。

```powershell
python -X utf8 -B Tools/run_scene_token_session.py $log --knowledge $knowledge --windows-asr ja-JP
python -X utf8 -B Tools/summarize_scene_token_session.py $closedLog $summary --knowledge $knowledge --events $supportEvents --presentations $presentationLog
```

支援なしでは作業観測を共通で行い、必要に応じて同じ認識ワーカーだけを起動する。既存研究の固定作業台映像を使うときは、VRのメインカメラとは別に、音声リスナーを持たない `SceneTokenBaselineCamera` を作業台に向けて配置する。停止中に `Scene Token → Trial → Existing research camera` を選んで開始する。同じ起動コマンドで作業知識を省き、熟練者PCで `/baseline` を開く。この条件では提案手法のToken画面と指導送信は利用できない。実映像の視点とQuest負荷、同時に使う既存の双方向音声は二端末で確認する。

集計は、確認済み工程の開始と完了、期待取付先に一致した記録、その他の既知の取付先、取付先不明の記録を区別する。別セッション・時計の指導や提示を拒否し、提示後に観測された発話・操作・工程変化を支援IDに関連付ける。合算する場合は `summarize_scene_token_session.py $summary1 $aggregate --aggregate $summary2 $summary3` を用い、条件と実行区分ごとに集計する。

`run_scene_token_session.py` は収録を閉じて支援・認識ワーカーの保存が終わると、実行フォルダーに `summary.json` を自動出力する。支援なし・カメラ条件で集計対象の工程と取付先を設定する場合は `--measurement-knowledge $knowledge` を指定する。この設定は集計時に使う。

個人別の履歴を集計する場合は、収録IDを仮名IDに対応付けるJSON（例 `{"session-a":"L01","session-b":"L01"}`）を用意する。

```powershell
python -X utf8 -B Tools/summarize_scene_token_session.py $summary1 $history --aggregate $summary2 --learner-assignments $assignments
```

履歴は仮名ID、工程、実行区分、支援条件ごとに出力する。既知の工程で欠測がない収録のうち、開始を観測した件数を完了率の分母に使う。取付先不明の通知は別件数として保持する。

履歴集計に `--skill-criteria $criteria` を追加すると、JSONで指定した `minimum_started`、`completion_rate_threshold`、`maximum_other_target_attachments` を使って習熟度を推定する。`overrides` に `learner`、`task`、`execution_mode`、`condition`、`level`、`reason` を持つ行を記録すると、推定値を残したまま熟練者が訂正できる。確認済みの値を次の収録の作業知識に `skill_assessment` として設定する場合は、`level`（`unknown`・`novice`・`experienced`）と `basis` を指定する。対象が確定した場面では、熟練者画面が初心者向けには具体的なヒント、経験者向けには思考を促す質問を先頭に表示する。

支援エピソードの学習用JSONLに外部注釈を付ける場合は `scene_token_work_support.py export $supportEvents $presentationLog $dataset --annotations $labels` を使う。注釈JSONLの各行は `session_id`、`clock_id`、`support_id`、`provenance`、`labels` を持つ。出力では注釈を `training_annotation` に格納し、提示後に観測された結果を元の観測欄に保持する。

学習ラベルは `composition`（C1〜C6）、`support_needed`（`yes`・`no`）、`action`（`clarify`・`hint`・`direct`・`status`・`hold`）を指定できる。モデルは判断時の実行区分、支援条件、工程状態、確認済み習熟度で分類し、異なる2収録以上でラベルが一致する場合に予測を出す。未知または不一致の条件では予測を保留する。判断時の `learning_context` がない旧形式の記録は学習対象から外す。

```powershell
python -X utf8 -B Tools/scene_token_learning.py train $trainingExport $policy
python -X utf8 -B Tools/scene_token_learning.py evaluate $heldOutExport $policy
python -X utf8 -B Tools/run_scene_token_session.py $log --knowledge $knowledge --learned-policy $policy
```

訓練と評価に同じ収録IDは使えない。稼働時は基準と同じ判断・根拠・対話文脈を維持し、JSON容量が増えない構成を採用する。学習した指導候補は既存の許可条件の範囲で熟練者画面に提示し、送信には承認が必要。モデル成果物はスキーマ版、訓練収録ID、訓練データのSHA-256を持ち、支援ワーカーは採用したモデルのSHA-256を判断履歴に残す。

提案手法の収録を開始し、新しいJSONLと作業知識を支援ワーカーへ渡す。配信サーバーも同じJSONLを指定する。認証用の `SCENE_TOKEN_PREVIEW_SECRET` は既存サーバーの設定を使う。

```powershell
python -X utf8 -B Tools/scene_token_work_support.py follow $log $knowledge --coach
python -X utf8 -B Tools/scene_token_live_preview.py serve --source-log $log --coach
```

熟練者はPCで `http://127.0.0.1:8765/coach` を開き、ユーザー名 `viewer` と共有秘密で接続する。別PCから開く場合は既存のHTTPS証明書とリッスン先を指定する。画面は工程・発話と対象・直近の操作や工程変化・取付先・指導後の記録を切り替える。観測根拠と推定候補を確認でき、理解度は未判定と表示する。

熟練者は確認質問、考えを促す質問、ヒント、直接案内から利用可能なものを選び、文章を編集して「初心者へ送信」を押す。モデルの推奨は提案欄に提示される。モデルを使う場合はワーカーの `--model-command` を指定する。対象が未確定なら直接案内を選べず、取付先を示す場合も位置は既存の根拠付き判断から供給する。二ターンの回答は、PCで「回答を聞いて対象を確定」を開き、元の質問と同じ話者の回答を選んで、表示された部品・工程を照合して確定する。Unityが現在の版と作業範囲を再確認して観測に記録する。作業状況が変わった場合は旧案内を終了する。

PCでは承認がワーカーに届いたことと、Unityが実際に表示・消去したことを別々に表示する。提示後の発話、操作、工程変化は時刻で照合する。Pythonの支援イベントには熟練者が送った文、選択種別、判断に用いたTokenを保持し、Unityの表示記録と後続Tokenを同じ支援IDで結び付ける。

## 優先Sの一工程通し試験

ワーカーの起動前に `--check-only` で設定を確認できる。収録開始前はログと作業知識を省略して、日本語認識器と接続設定を先に調べる。全設定を確認する場合は、今回の収録と、その収録IDに結び付いた作業知識を指定する。

```powershell
python -X utf8 -B Tools/run_scene_token_session.py $log --check-only --knowledge $knowledge --windows-asr ja-JP --listen $unityHostIp --cert $serverCertificate --key $serverKey --model-url $modelUrl --model $modelId
```

認識器の初期化、証明書と鍵の組、モデル接続先の形式、元ログと作業知識の一致を確認する。認証情報は設定有無だけを出す。`configuration_ready` はPC側の設定判定。別PCの証明書信頼とHTTPS到達性、Questマイク、Photon Voiceの双方向音声、実モデルの応答は実試行で確認する。設定確認後は、同じ引数から `--check-only` を外して起動する。

| 観測点 | 試行で保存する証拠 |
|---|---|
| Questの組立・日本語発話 | 新規の収録ID、録画、マイクのWAV、発話区間と認識結果、部品と工程ID |
| 双方向音声・別PC | 双方向の送受話記録、熟練者PCの認証付き画面、Tokenの観測境界が更新された記録 |
| 実LLM・熟練者の判断 | モデルの実応答、候補と根拠、対象の確定、選択・編集・承認した指導のID |
| Quest提示と指導後 | Quest録画、Unity提示イベント、同じ支援IDの後続取付・工程イベント、PCへの反映 |
| 構成検証 | 同じ新規ログの独立観察と要求ファイル、構成別JSON・判断・根拠。通信量と総遅延は別途実測 |

`summary.json` の `linked_approval_display_attachment_and_completion` に、承認文と指導種類がUnity提示記録に一致し、同じ支援IDの提示後観測に所定の取付と工程完了が記録されたエピソードが出る。録画、実モデル応答、別PC動作も併せて確認する。空の場合は、`support` の提示照合結果と提示後イベントIDを確認する。

### 当日の操作順

1. **両端末の準備。** UnityホストでQuest Linkを接続し、Windowsの入力デバイスとUnityの `Microphone` 欄にQuest用デバイスが表示されることを確認する。Photon Voice用に、作業シーンを別フォルダーへ同じファイル名 `Drone Training Capture.unity` でコピーして開く。自動収録アダプターはシーン名で有効になる。作業側のコピーに `GameObject → Scene Token → Remote Voice (Quest)`、熟練者側のUnityシーンに `Remote Voice (PC)` を配置する。熟練者PCは通話用Unityと支援用ブラウザーを使用する。両側のPhoton設定とルームコードを一致させ、Actor IDは役割ごとに割り当てて観測IDとそろえる。 [両端末の設定](remote-study-voice.md)
2. **Unityホストで収録を開く。** Play前に `Scene Token → Trial → Proposed support` を選び、録画を開始してからシーンをPlayする。Game画面の「ログのパスをコピー」で新しい `observations.jsonl` を控える。[作業知識の例](fixtures/unity-observation-v1/work-support-knowledge.example.json) を今回用にコピーし、確認した工程・部品・取付先のIDとラベル、根拠を入れる。`Phase / part used by phase / relation ID` で `Declare/update phase part` を押す。現物で取付前と確認できた場合は `Record verified unattached state for phase part` を押す。
3. **接続を確認する。** Unityホストの起動端末でプレビュー認証とモデル認証を設定し、上記の事前確認を実行してから起動する。熟練者PCは証明書が信頼できる状態で `https://<Unityホスト>:8765/coach` を開き、`viewer` で認証する。観測境界と工程が更新されることを確認する。Photon Voiceを両側で入室させ、QuestのXとPCの `Hold to talk` を使って、片方向ずつ送受話を確認する。
4. **質問と回答を録音する。** 対象部品を把持し、録音デバイスと話者IDを確認する。「発話を録音」→「これはどこにつける？」→「発話の録音を停止」と操作する。簡易画面では発話IDが自動発行される。実際の通話も確認する。熟練者が聞き返し、初心者は同じ方法で「基板です」などを別の発話として録音する。認識結果がPCに表示されるまで待ち、必要な訂正は対象確定前に `Correct recorded transcript` で行う。
5. **承認・提示・作業結果を照合する。** 熟練者が `回答を聞いて対象を確定` から質問・回答・対象を確認し、実LLMの候補と根拠を確認する。指導を選択・編集して `初心者へ送信` を押す。初心者側で表示内容を確認してから取り付け、SDK工程完了とPC側の結果反映を確認する。「収録を終了…」→「終了して保存」で閉じ、録画、観測JSONL、WAV、実行フォルダー、`summary.json`、支援IDを同じ試行として保存する。

## 次のQuest試行と独立採点

通し試験の新規収録を比較する場合は、[要求ファイルの例](fixtures/unity-observation-v1/composition-requests.example.json) をコピーし、今回のセッションID、映像に対応する観測境界、工程・部品・発話IDを入れる。64組合せまで実行する場合は `exhaustive` を `true` にする。独立観察者は録画と音声から先に期待値・期待する保留を記録し、元ログとの対応が確認できた根拠IDを別欄に記す。その記録を `provenance` と `expected` に反映する。作業段階・人物の仮名ID・役割・確認済み習熟度を `context` に記入し、要求が同じ場合と要求自体が違う場合を分けて比較する。用意できた観察と照会から評価し、未確認の属性には値を補わない。

```powershell
python -X utf8 -B Tools/run_quest_research_trial.py inspect $log --different-from $previous
python -X utf8 -B Tools/run_quest_research_trial.py evaluate $log $out --evidence-kind new-quest --different-from $previous --composition $requests --composition-only
```

`$previous` は既存実機収録のID、`$out` は新規の出力先。結果は `composition.html` と `composition.json` を確認する。`speech-target` 照会は、同じ受信条件で直接関係と工程を経由する関係の候補・根拠・不採用理由も出す。判断数・保持率・容量・ローカル処理時間の定義は、[構成比較の手順](scene-token-composition-workbench.md)を参照。

Quest Linkの音声を使う場合は、Windowsに表示されるQuestの入力デバイスを確認し、Unityのマーカー欄に同じデバイス名と作業者の仮名ID・固有の発話IDを入力する。`Start microphone utterance` と `Finish microphone utterance` で一発話を録音する。最長12秒。開始・終了は作業操作と同じUnity収録時計に記録する。これは操作者が指定した録音区間である。認識結果の取り込みを確認してから収録を終了する。

```powershell
python -X utf8 -B Tools/scene_token_support_dialogue.py $log --watch --asr-command powershell -NoProfile -ExecutionPolicy Bypass -File Tools/Invoke-SceneTokenWindowsAsr.ps1 -Culture ja-JP
python -X utf8 -B Tools/scene_token_work_support.py follow $log $knowledge --dialogue hint --model-source $modelId --model-command python -X utf8 -B Tools/scene_token_model_http.py --url $chatCompletionsEndpoint --model $modelId
python -X utf8 -B Tools/scene_token_composition_client.py $origin --dialogue $utterance --purpose locate-part --ca $certAuthority
```

認識ワーカーと支援ワーカーは別ターミナルで起動する。利用するモデルが認証を求める場合、モデルアダプターは環境変数 `SCENE_TOKEN_MODEL_API_KEY` を読む。モデルは許可された支援種別のJSONを返す。受信側の `understand` は発話と作業の意味を返し、`locate-part` は対象が確定し新しい位置観測がある場合にその部品の座標と根拠を追加する。受信側は要求した発話IDとソース版を照合し、要求・応答の本文サイズと往復時間を出力する。

「これはどこにつける？」は対象を登録せず一つの発話IDで録音する。確認が表示されたら、同じ話者IDで「基板です」を新しい発話IDに録音する。双方の文字起こしの取込後、操作者が発話を聞いて対象を確認し、`Original question ID` に元のID、現在の発話IDに回答のID、部品欄と工程欄に確認済みのIDを入れて `Confirm target from reply` を押す。順序違い、別話者、同じ回答の二重登録は受け付けない。元の質問を対象確定済みとして再評価し、取付と位置の根拠が揃えば直接案内する。案内の動作確認には `--dialogue direct` を、取付先を明示しないヒントには `--dialogue hint` を指定する。合成日本語音声でWindows ASRとPCの支援ワーカーを確認したとき、回答の「基板です」は「基盤です」と出力された。対象の登録は操作者が確認したIDを使う。

認識後に文字を訂正する場合は、対象の確定前に、元と同じ話者・発話IDと訂正した本文を入力し、`Correct recorded transcript` を押す。訂正は直前の文字起こしを指す別イベントになる。Tokenは最新の本文を使い、訂正前のイベントと元WAVのハッシュも保持する。すでに対象確定に使った質問・回答の訂正は受け付けない。終了要約では元の文字起こし件数と訂正件数を個別に記録する。

提案手法の対話支援を試す場合は、発話の話者IDと発話IDで `Speech start/end` を記録し、明示対象があるときだけ同じ発話IDに部品・工程の関係を登録する。文字起こしは `Record transcript (manual text)` で登録できる。外部認識器を使う場合は発話に対応するPCM16 WAV（最大30秒）を用意し、WAVを標準入力で受けてUTF-8の本文を返す既存認識器アダプターを指定してからUnity側でインポートする。インポートは現セッションと話者・発話マーカーを照合し、WAVハッシュを保持する。既存の音声基盤は専門家の助言WAVの保存と会話伝送を備える。今回の発話統合はWAVの明示対応を使い、Questマイクからの自動発話分割や話者同定は実機で確認する段階にある。

```powershell
python -X utf8 -B Tools/scene_token_support_dialogue.py $log $actor $utterance $wav --asr-command <WAVを読むアダプターと引数>
python -X utf8 -B Tools/scene_token_work_support.py follow $log $knowledge --dialogue hint
python -X utf8 -B Tools/scene_token_work_support.py follow $log $knowledge --dialogue direct --model-source <出典> --model-command <JSONを読むモデルアダプターと引数>
```

本文と明示関係から発話目的の候補、部品、工程、対象部品の直近操作を抽出する。工程状態と直近操作はToken境界の値である。既存モデルを使う場合は、抽出済みの項目、根拠ID、作業知識のラベル、許可した応答種別を渡し、`{"action":"clarify"}` などの種別だけを受け取る。事実・座標・表示文は既存の確定判断とテンプレートで供給し、自由生成文や許可外の結果を表示しない。対象が確定しなければ確認か保留。対話オプションを省略すると従来のルールベース案内を使う。支援記録には抽出結果、選択結果とモデル出典、Unityで表示した文を保持する。

既存の配信サーバーで `--source-log` を指定し、認証付き `POST /dialogue/context` に発話IDを渡すと、音声波形や全Tokenを同梱せず、発話本文、対象、工程、根拠IDとソースの版を取得できる。認証は既存のBearer経路を用い、別PCで受け付ける場合のTLS設定も既存の要件に従う。明示した旧版への要求は409で返す。同一PCのHTTP経路は確認済み。別PC・実モデル・実音声での検証は残る。

1. Quest Linkを接続し、実操作用Fusionプロジェクトの `Drone Training Capture.unity` をPlayする。Game画面で録画を開始し、実行中の `SceneTokenAssemblyCapture` を選んで `showManualMarkers` を有効にする。画面に出る新セッションの `observations.jsonl` のパスを控える。
2. 通常組立を別セッションで収録する。対象SDK工程と実際の作業名を先に控え、取付操作とSDK完了通知が分かるように録画する。終了時は `Finish observation recording` を押す。
3. 次のセッションで、対象部品ID・取付先・工程を映像または観察者と確認する。取付、取外し、再取付の各直後に状態が見えるように残す。単に把持した、吸着が失敗した、取外し操作がSDKで許されなかった場合も実際の結果を記録する。
4. 発話試行では協力者が発話IDと対象関係を入力する。明示ありでは部品と工程を登録し、発話開始前の関係を使う時点照会に備える。明示なしでは新しい発話IDに切り替え、部品・工程の対象関係を登録しない。どちらも `Speech start` と `Speech end` を発話に合わせ、実音声は録画側に残す。観測器のマーカー自体は録音ではない。
5. 映像を見た別の採点者が、照会時点、見えた状態、対応する部品と工程、映像時刻を記録する。元ログも使って根拠IDへの対応を別欄で確認する。判断結果の記録に `root_checked`（真偽）、`clarifications`（回数）、`elapsed_ms`、回答または保留を保存できる。

新規ログと注釈を指定し、評価出力は新しいパスにする。

```powershell
python -X utf8 -B Tools/compare_live_judgment.py $log $basicReport --task $sdkProcessId
python -X utf8 -B Tools/compare_compound_judgment.py $log $compoundLabels $compoundReport
python -X utf8 -B Tools/compare_attachment_representations.py $log $attachmentReport --annotations $attachmentLabels
python -X utf8 -B Tools/compare_scene_token_ablation.py $log $ablationLabels $ablationReport
```

別PCでは既存のHTTPS設定でブラウザ表示を受ける。目的別の送信構成を試す場合は、Unityホストに `serve --source-log` を起動して、熟練者PCからクライアントの `--coverage full` と `--coverage latest` で同一要求を送る。最新のみと途中欠落は別条件として記録する。途中欠落の再現には上記の除去評価を使い、実通信時の欠落として集計しない。人による利用評価は、正解を表示しない画面で行う。

## 五要素の除去・代替評価

`compare_scene_token_ablation.py` は既存比較と独立した評価経路。状態は区間末の状態・集約、イベントは元操作・工程・発話マーカー、関係は明示された対応、メタ情報は判断で使うセッション・区間・時刻・版・連番、外部参照は対応版の根拠レコードを照会する情報と定義する。32通りのマスクに加えてメタ情報を一項目ずつ隠す。受信フレームを構築するための識別情報は保持し、判断で使える情報は別に制約する。この試験は物理JSONから全識別情報を除去する試験ではない。外部参照にはセッション・版が必要で、欠ける候補は無効とする。

観測JSONLと事前に用意した注釈JSONを入力する。注釈には `provenance` と `cases` を指定する。各事例は `id`、`at`、`request`、`expected` を持つ。照会条件はF（全区間）、W（最新のみ）、RA（途中の取付あり区間欠落）、RE（途中の取付なし区間欠落）。各条件への期待値は `{"value":...,"roots":[...]}`、保留は `{}`。Q1〜Q6の根拠は既存の回答形式に含まれる。Q7〜Q14では `roots` を別に指定できる。現実の操作との一致を検証する場合は、映像の時刻・対象ID・観察者・合否を独立に記録し、元ログと同じ観測から正解を作らない。

既存の接続状態・関係・座標・時間・参照・差分の比較を併用する。全履歴が揃えば現在状態を再計算でき、集計済みの回数を使えば回数の照会を代替できる。回数から順序や時刻は復元できない。発話対象の間接経路に使う関係が一意であることが必要。外部参照の再生試験は、共通受信器で利用可能な元レコードのストアを模擬する。転送サイズは構成候補の直列化サイズであり、別取得した根拠の転送を含む総通信量ではない。

最小構成は、正答と要求根拠の両方を満たした評価候補を事後に集計する。項目数の最小、直列化サイズの最小、どの要素を除いても成立しなくなる構成を分けて出力する。汎用対照としての事前固定の動的抽出には正解や事後の最小構成を渡さない。

実機で検討する要求の例として、組立中の初心者は「次の部品と取付先」、修理中の熟練者は「外した部品と再取付の順序」、点検終了時の監督者は「現在の接続と根拠」を対象とする。役割ごとに異なる照会を選ぶ比較と、同じ接続照会で根拠要求だけを変える比較を分ける。これらは収録前の設計例で、参加者が実際に選んだ要求ではない。

参加者の回答を採点する場合は `--human-decisions` に別のJSON配列を渡す。各行に仮名化した `participant`、`case`、`condition`、`mode`、`decision`（answer/hold）、`elapsed_ms` を記録し、回答時には `value` と必要に応じて `roots` を入れる。正解を表示する画面とは独立して計測する。

## 判断条件による構成と送信側の照会経路

- 構成時に作業（組立・点検・修理）、役割、習熟度、段階を記録する。同じ判断・精度・根拠に対する候補を、属性だけで排除しない。役割や段階が照会自体を変えるかは独立した作業観察で評価する。
- 現在の接続状態はスナップショット・全履歴・既受信基準との差分、位置はUnityワールド座標とX=0平面に対する側、発話対象は明示関係と工程からの関係経路、作業経過は区間内の回数・順序・時刻付き履歴を選択できる。曖昧な明示関係を間接経路で上書きしない。位置の側は観察者から見た左右を表さない。
- 根拠ID、元レコード同梱、版とハッシュ付きの追加取得を区別する。連続性が必要な照会は要求区間が揃わなければ保留する。複数照会では同一のフラグメントを一度だけ載せる。同じ代替表現を総当たりする汎用方式を比較対象にする。
- Unityホストで `scene_token_live_preview.py serve --source-log <観測JSONL>` を起動し、受信PCで `scene_token_composition_client.py <origin> <requests.json>` を実行する。要求JSONの例は `[{"purpose":"attachment","subject":"部品ID","precision":"target","proof":"root"}]`。複数バッチを連続実行する場合は要求配列の配列を渡す。既存の `SCENE_TOKEN_PREVIEW_SECRET` を両側で使う。比較用に保存した収録は最終区間を参照し、追記中の収録では確定区間だけを使う。
- 受信側は同じセッション・時計・対象の基準状態を保持し、送信側が一致する基準を確認したときに差分を適用する。外部の根拠は版とハッシュで照合して再判定し、版が変われば保留する。根拠キャッシュは同一版内、基準状態は同じクライアントの実行中で再利用する。HTTP本文のサイズと往復時間を出力する。
- 別PCでは既存のHTTPS・証明書設定を用いる。既存のv1プレビューのPOST、Photon、音声設定には変更を加えない。新しい経路は照会時にホストのログを読むプル方式であり、長時間の高頻度取得、継続的な計測、発表用ブラウザUIとの統合は別途検証する。

### 新規Quest収録時の独立注釈

1. ドローン本体の部品ID・取付先ID・SDK工程IDを、実物に対応する画面または観察者の記録で確認する。保存ログ由来の候補表には未確認の訓練用オブジェクトも含まれる。
2. 対象部品を取り付け、取り外し、同じ対象を再び取り付ける。各操作とSDK工程完了を映像または独立メモに残す。部品IDごとに正しい取付先を確認する。
3. 発話ID、話者、部品と工程が明示された質問を記録する。次に別の部品を把持したまま対象を明示しない質問を記録する。可能なら明示対象の変更・撤回を1回行う。映像・発話と収録時計の対応点も残す。
4. 取得済みログに合わせて合否を変えず、`compare_live_judgment.py`、独立注釈を使う `compare_compound_judgment.py` および `compare_attachment_representations.py --annotations` を適用する。役割・習熟度・段階の効果は、事前に同一照会を割り当てた条件と、参加者自身が異なる照会を選んだ条件を別に記録する。

## 接続状態の代替表現と独立照合

`compare_attachment_representations.py` は、区間末スナップショット、セッション開始からの対象部品イベント、既受信の基準状態からの差分を、同じ取付先照会で比較する。照会では状態表示、元レコードによる確認、既知の基準からの再計算、開始からの独立再計算のいずれかを指定する。候補の選択器には方式・容量・根拠有無・基準ハッシュだけを渡す。対象、セッション、時計、区間、基準ハッシュ、イベント順と時刻が合わなければ保留する。履歴による再計算は、観測取得と区間の連続性を信頼する条件で評価する。区間内の未観測イベントや、信頼できない送信側による省略を検出する仕組みではない。

新規試行では `--annotations` に映像・観察者の記録に基づく JSON を指定する。形式例は `{"provenance":"観察者・映像の時刻対応","part":"対象ID","expected":{"12":{"attached":true,"target_id":"取付先ID"},"15":{"attached":false,"target_id":null}}}`。照会時点と対象IDは比較前に確定する。出力の `catalog_review` は確認候補であり、観測された取付先を正しい取付先とは扱わない。訓練用オブジェクトの除外と正しい工程・取付先の確認後に、別途Q7〜Q14用カタログを作る。

## Q7–Q14の追加評価とPC照会

Q1〜Q6の固定評価は維持する。Q7〜Q14は、観測JSONLと、映像や独立観察から作成した注釈を `compare_compound_judgment.py` に渡す。注釈に `provenance`、`cases`、必要なら `catalog` を記載する。各caseの `id`、`at`、`request`、`expected` を事前に決める。期待値は受信条件ごとに `F`、`W`、`R`、共通なら `all` で指定する。既知の回答は `value` と `roots`、保留は空のオブジェクトとする。映像等の対応時刻と観察者をprovenanceに記載する。報告に観測・注釈・評価コードのハッシュを記録する。

カタログの `parts` には対象ドローンの部品IDだけを列挙する。部品ごとに確認済みの `target_id` を記録する。必要部品の範囲を確認できた場合に限り `complete` を有効にする。実機のランタイムIDと定義を対応付ける作業は収録・注釈時に行う。Q10は既知の未取付部品を返す。誤った取付先の判定はQ8で行う。

Q13の操作は同じ話者・対象部品について発話マーカー直前に確認できた操作であり、発話中にも操作していたことは証明しない。工程状態は発話より前の通知を調べる。Q14の指示マーカーと指示先の作業者は独立注釈で指定する。後続の操作を返し、指示に従った因果関係は判定しない。明示対象または発話までの履歴が不足する場合は保留する。

ライブ受信の `serve --catalog <json>` で部品範囲を指定できる。PC表示から目的・根拠・比較方式を選べる。理由、判断、受信済みの元レコードを表示し、同じ区間・版の根拠を再取得できる。照会時の項目選択は受信側で行う。送信側から届く逐次v1の形式とPhotonは維持する。区間履歴が必要な照会や、元記録が受信側にない追加要求は保留になる。連続照会・キャッシュ・一括取得はオフライン評価で比較する。

## 接続状態・複合照会・ライブ表示の追加

- 接続状態は部品IDごとの区間末状態として保存する。既存の取付スナップショットと取付・取外し通知を根拠とし、把持・リリースでは変更しない。取付先と異なる取外し通知が来た場合は状態を不明にする。接続状態は、開始からの取付イベント累計とは別に復元する。
- `attachment_count` 照会には明示的な部品ID一覧を渡す。一覧内に未観測や矛盾のある部品があれば数を確定しない。SDK通知が届かなかった操作や、一覧に入っていない部品については、この照会から分からない。
- `reattachments` 照会は、同じ部品IDの取外しと後続の取付を元イベントID付きで返す。開始時点からの履歴が揃っていない場合は保留する。取付先が変わった場合も記録し、やり直しの意図や操作の正否は判定しない。
- `speech_context` 照会では、話者を示す発話マーカーと明示された対象部品・工程の関係を照合する。根拠が揃えば現在の工程状態と部品の最終観測操作も取得できる。これらは照会時点の観測であり、発話と操作が同時であることや因果関係を意味しない。
- PCプレビューは部品の接続状態と根拠を表示する。ライブ表示では初回受理以前の範囲と、受理時に番号が飛んだ範囲を区別する。最新区間で表示を復元し、過去の区間の配送完了や修復は保証しない。
- 既存のQuestログ101,240件・494区間を再生して観測の完全一致を確認。最終区間には根拠を持つ取付状態40部品IDが残った。このログには操作者以外の訓練用オブジェクトの記録も含まれるため、ドローンに付いた部品の総数には使わない。取外し・再取付、複合発話の実機検証には新しい収録が必要。

2026-11-17。研究題目「VR遠隔協調作業(意味的空間音声・通信手法)のためのScene Tokenの構成」。今回は既存のドローン取得モジュールを活用し、最新評価への接続経路を実装した。**新規の人によるVR協調作業収録は未実施**。自動Unity取得、過去の取得ログ、人の新しい実操作を区別する。

## 現在の処理経路

```text
実操作用Fusionプロジェクト：Drone Training Capture
  ├ 既存AssemblyCaptureRecorder / DroneAssemblyEventBridge
  │  SDK把持・解放・取付・工程コールバック
  ├ SceneTokenCaptureAdapter（追加、元SDK/Prefab/シーンは維持）
  │  対象物/登録済み作業者のTransformサンプル、明示マーカー
  └ SceneObservationRecorder → observations.jsonl
                       ↓ Pythonのオフライン処理
  観測検証・1秒区間化 → scene-token-unity-observations/1
  状態/イベント/独立関係/根拠/完全snapshot
                       ↓
  F/W/R受信 → 状態・記録履歴・対象/担当・関連性の復元
                       ├ 問別結果・証跡を保存
                       └ 既存replay形式の派生ビュー
                                      ↓
研究用Unity：SceneTokenAudioReplay → SemanticSpatialAudio → Renderer
```

ファイル接続。実操作側のリアルタイム音声や二端末通信へ接続したものではない。音声側のアルゴリズムは変更せず、研究用Unityで復元ビューから既存の制御に届くことを検証した。

## 追加実装と取得内容

研究リポジトリのAssets/Scripts/SceneTokenAudio/Capture/SceneObservationRecorder.csはSDKに依存しない。Integrations/UnityCapture/SceneTokenCaptureAdapter.csは既存AssemblyCaptureRecorderに型付きで接続する実操作用アダプター。Tools/Install-UnityObservationCapture.ps1で既存モジュールをZIPバックアップし、観測・表示とそのテストのソースおよびmetaを導入する。

導入先：C:/Users/acd-pc67/Downloads/fusion-vr-training-2.0.6/Assets/SceneTokenResearchIntegration。実行時、アクティブなDrone Training Captureシーンの既存レコーダーへアダプターを追加する。型/メンバー探索の既存性能修正を置換していない。

|対象|取得・意味|
|---|---|
|位置|対象物と、既存モジュールが登録した作業者頭部のUnity world座標。約0.25秒間隔＋callback時にサンプル。未登録の作業者位置を作らない|
|空間pair|既存collectorの距離/遮蔽が取得できた場合のみ保持。遮蔽-1は不明。欠けた遮蔽を0として利用しない|
|把持・解放・取付/解除|SDKのgrab_confirmed / release_observed / attachment_registered / attachment_unregistered。初期snapshotを操作回数へ加えない|
|操作主体|把持callbackの直接ID/authorityだけを確認済み主体として扱う。解放のprevious_confirmed_grabberを解放者へ昇格しない。取付者も補完しない|
|工程|ReadyToStart→not_started、Started→started、Succeeded→completed。Disabled/Paused/Finished等は不明のまま元statusを保持|
|発話|明示的な開始/終了マーカーと話者/発話ID。マイク録音・実際の発話検知・ASRではない|
|基本関係|refers_to / assigned_to / requiresの明示追加・更新・撤回。対象や担当を同時操作から推定しない|
|欠測|観測者が把握したgap、アダプター変換失敗、予期しない無効化を記録。ログ化前に気づかず失ったSDKイベントまで検出できるとはしない|

SDK工程IDは既存LearningActivityのIDで、ドローンの部品ごとの作業段階と同一ではない。個別組立段階を評価する場合は対応表/明示phase IDと確認基準が必要。Finishedや発話報告だけで組立完了としない。座標はUnity world値で、実空間との校正精度は未検証。

## 観測・復元契約

観測形式unity-scene-observation/1にsession_id・clock_id・sequence・event_id・観測時刻・座標系・execution_mode・元callback ID・sourceを保持する。同じ観測時刻の複数イベントはsequenceで順序を維持し、物理発生順の証明には使わない。異なるsession/clock、欠番/重複、逆行時刻、不正位置を拒否する。

新しい取得ログはunity_runtime_unverifiedまたはunity_pc_automation。モードは実行ラベルであり、人が操作したことの自動証明ではない。過去のネイティブログはunity_callback_archive_unverifiedとして取り込み、元の24観測をnative_recordとして完全保持する。

Tools/unity_observation_pipeline.pyは観測値を意味別に状態/イベント/独立関係へ分ける。1秒区間は観測受付時刻に基づき、ceil(観測時刻)の境界で利用可能にする。境界前の観測先取り、状態初期値の捏造はしない。独立関係と関連性規則workflow-relevance/1は既存研究実装を再利用した。

実験用のcapture Tokenは観測由来のstate_end、元イベント列、基本関係、工程状態、根拠参照先、catalog完全性/版、毎秒snapshotを保持する。既存context/audio/relations本体のschema置換ではなく、実取得の来歴と複数対象を保持する接続用の評価封筒である。

Fは開始から評価点まで、Wは評価点単独、Rは中間通常区間1つを欠落（上側中央値）、再取得なし。現在状態と関係は完全snapshotから復元するが、全セッションの操作履歴/回数には完全な受信履歴が必要という保守的契約を維持。回数は「記録された操作」で、現実世界で起きた全操作数の保証ではない。

送信前の観測自体にgapが宣言された場合、後続のcacheだけで世界の状態が再確認されたとはせずunavailableとする。完全再観測によるsource gap解除は未実装。伝送Tokenの欠落と、観測自体の欠測を混同しない。

defaultでは工程依存カタログを不完全とする。catalog_complete=trueには根拠付きの明示宣言が必要。未収録の担当・発話対象・依存を空の完全グラフにして関連性falseへ変換しない。

## 音声接続

audio_route設定がある場合、Pythonがspeaker/listener/utteranceを固定したscene-token-audio-replay/1を出力。新capture TokenのSHA256と組にし、既存SceneTokenAudioReplayで読み込める。C#が新Tokenを直接意味復号するのではなく、Pythonの復元ビューを利用する既存境界を維持する。

関連性・発話状態・遮蔽・根拠が揃う場合だけ制御を許す。遮蔽/発話確認時刻の有効期間と次境界で期限を制限し、cache発行だけで観測時刻を更新しない。工程の完了記録へ一律3秒の寿命を課していない。種類別の最適鮮度値や担当関係の一般的競合解決はまだ検証していない。

担当がP02→P03へ変わると関連性が変わり、担当撤回で意味制御が解除されることを、UnityのAudioSource/既存Rendererで確認した。位置と距離減衰を変更しない。知覚効果や人による聴取確認ではない。

## 今回の取得データと結果

|データ|内容|評価できたこと/制約|
|---|---|---|
|新規Unity自動取得|23観測、6 Token（0〜5秒）|実TransformとPhysicsで位置/遮蔽を取得。操作・工程・関係・発話はPlayModeスクリプトがAPIを駆動。人のVR操作ではない|
|過去のドローンcallback取得|元24観測、正規化106観測、78 Token（0〜77秒）|既存2把持/2解放/2取付と工程通知・位置を取り込み。発話/担当/対象関係は未収録。VR人操作としての来歴を新たに認定していない|

新規自動取得には別JSONの作者期待値15問を用意し、生成器/復元器へ期待値を渡していない。

|受信条件|適用問|作者期待値との正答|既知問正答|誤断定|unavailable|
|---|---:|---:|---:|---:|---:|
|F|15|15|13/13|0|0|
|W|15|12|10/13|0|3|
|R|8|6|4/6|0|2|

2問は担当撤回後のunknownが正解。1秒の7問は中間区間がなくR適用外。W/Rで失った問は記録操作の全履歴/回数。新データの意味内容が同じなので既存13ケースや87問の成績と合算しない。これは作者設計のUnity自動機能試験で、独立評価やVR協調作業の効果実証ではない。

過去データは元観測と正規化後の観測を完全保持してTokenへ往復。独立期待値がないためaccuracy/誤断定数はnullとし、復元出力だけを保存。解放者/取付者の不明4件を補完していない。発話や担当を人工的に付け足していない。

## 使い方：実操作の収録

1. 実操作用UnityでAssets/Training/Scene/Drone Training Capture.unityを開いてPlayする。既存Fusion接続/ドローン生成を使う。別の配置サンプルへ移行しない。
2. Play開始時に自動収録する。発話・担当・対象・依存を明示的に記録する場合や、Game画面で保存先を確認する場合は、実行中のSceneTokenAssemblyCaptureを選び、SceneTokenCaptureAdapterのshowManualMarkersを有効にする。
3. 把持・解放・取付と工程操作を行う。発話対象の部品は Speech target part で発話ID・部品ID・関係IDを、工程が使う部品は Phase part で工程ID・部品ID・関係IDを指定する。部品IDは観測の object_id と対応させる。PCプレビューには直接指定、または直接指定の記録がなく工程から一意に決まる部品と根拠を表示する。マーカー上の工程宣言はSDK工程記録とは区別してsourceに残る。発話対象や担当を撤回後に再追加する場合は新しいrelation IDを使う。
4. UnityのPlayを停止すると自動でセッションを閉じる。Playを続けたまま収録だけ終了する場合は「Finish observation recording」を押す。収録コンポーネントの途中無効化はgapとして記録する。保存先はApplication.persistentDataPath/SceneTokenObservations/<session>/observations.jsonl。
5. 新しい出力先へ下記のPython処理を実行する。カタログ完全性を未確認のままtrueにしない。

```powershell
python -B Tools/unity_observation_pipeline.py "C:/path/to/observations.jsonl" SceneTokenLogs/vr-first --config docs/fixtures/unity-observation-v1/live-config-template.json
```

`--queries`なしでは復元出力と来歴/整合性を保存し、正答率を計算しない。独立注釈または明示した作者期待値を別ファイルとして準備してから評価する。初回収録では完了判定・担当交代・同時操作・欠測の観測資料を残し、未観測の事実を正解へ推定補完しない。

音声利用では実際に取得/宣言したspeaker・listener・utteranceにaudio_routeを設定する。対応する空間pairが未取得ならknown=falseになる。研究用Unityの既存プレビューでsourceId/listenerIdとToken/replay TextAssetを合わせる。Fusion側の実音声経路へ直接組み込んだとは扱わない。

## 検証と保存

- Python155/155成功（新規10）。過去の145試験も再実行。
- 研究用Unity EditMode69/69、PlayMode19/19成功。自動取得3試験＋新データからの音声制御1試験を追加。
- 実操作モジュールの分離Unity EditMode2/2、PlayMode17/17成功。SDK stand-inは分離側だけに置き、本番へコピーしていない。callback接続試験は自動API駆動で、Fusion通信/Quest操作成功の証明ではない。
- 自動取得/過去取得の採用はSceneTokenLogs/unity-observation-{automation,archive}-v1-final。選別レポート・4 XML・導入ソースhash・backup ZIP hashはEvaluation/unity-observation-v1。素材とToken/派生ビューをhash照合済み。
- root Unity fixtureはAssets/Tests/Fixtures/UnityObservation。生成元は実行したUnity PlayMode取得ログ。C#で期待値用JSONを作って代用していない。

初回の-v1出力は処理調整前の診断で、採用は-final。新規のVR人操作、Quest単体、二者協調の実データ、独立正解、原音声の別経路同期は未検証。

マイルストーンの1〜3は取得実装・自動Unityデータ・過去callbackで接続を検証した。4の「新しい実VR作業で同じ評価を再現」は、人の収録と正解資料が必要で未完了。既存の未コミット作業を保持し、commit/pushなし。
