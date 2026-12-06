# Quest 3実機検証フェーズ

目的は通常のQuest 3操作で作業を収録し，Scene Tokenの情報構成とペルソナ実験に必要な改善点を特定すること。既存のUnity自動操作は比較・回帰用に使用する。

## 実機での試行

PC側ではUnity 6000.0.58f2で `C:/Users/acd-pc67/Downloads/fusion-vr-training-2.0.6` を通常起動する。対象シーンは `Assets/Training/Scene/Drone Training Capture.unity`。実験管理の研究コード設定が `C:/Users/acd-pc67/vr-scene-token-audio` を指すこと、Play前に `Scene Token → Trial → Record detailed poses (1 Hz)` が有効なことを確認する。Unity自動操作は別の起動経路で、`python -B Tools/run_fusion_persona_session.py "<Unity.exe>" "<Fusionプロジェクト>" "<新規出力先>" --persona "<設定JSON>"` を使用する。同じプロジェクトを開いているEditorを閉じてから自動操作を実行する。

1. Quest 3を装着しQuest Linkホームが表示されることを確認する。Unity 6000.0.58f2でFusionプロジェクトの `Drone Training Capture` を開く。
2. `Scene Token → 実験管理` で「支援なし」を選び，「実験開始」を押す。作業台・左右眼の表示・頭部追跡・左右コントローラーを確認する。表示が不安定なら操作を中止し，実験管理のXR診断とUnityログを保存する。
3. 録画できる場合は開始時刻と収録IDを控える。組立を普段どおり進めて，複数部品に触れる。作業中に迷ったことや確認したいことを自然に発話する。追加試行は探索，回転，取付不成立，取外し，工程確認のうち初回で観測できなかった場面に絞る。使用部品と順序は固定しない。
4. 実験管理で終了し，観測ログのパスと録画時刻を控える。認識の完了を待つ。対応する性能CSVはUnityの `[Performance] output=` と今回の開始・終了時刻で選ぶ。性能記録の時計・識別子と正規化観測ログの識別子が別の場合がある。

### 録画と同期点

1. PC上のUnity Gameビューを、手元と対象部品が見える画角で録画する。マイクも録画する場合は音声レベルを確認する。収録開始前に録画を開始し、「実験終了・保存」の後まで一続きで残す。試行ID、開始・終了時刻、録画ファイル名を控える。
2. 自然な組立の前後に、置いた部品をゆっくり持ち上げて戻す同期区間を設ける。開始側・終了側の映像で同じ操作を見分けられるよう、対象と順序を控える。必要なら途中にも同期点を残す。独立採点は同期用操作を除いた区間で行う。
3. 映像の同期点は再生位置の秒数、ログ側は対応する `grab` または `release` の `observed_at_s` を使う。録画上で時点を区別できる同種のイベントを前後に選び、根拠と対応する観測IDを `alignment_basis` に記録する。映像フレーム間隔、コールバックの時点と見かけの動作との差を考慮し、採点前に許容誤差を記録する。対応が確認できない場合は時刻照合を保留する。
4. 終了後は実験管理の「ログ保存フォルダーを開く」で `observations.jsonl`、`session-audio*.wav`、発話別WAV、生成された場合は `experiment-whisper.jsonl` を確認する。性能CSVと未編集の映像は同じ試行IDに紐付ける。

### 独立注釈

注釈者は元映像から、判別できる範囲と操作・部品・映像時刻を記録して固定する。操作は `grab`、`release`、`attach`、`detach`。映像から判断できない区間は採点範囲から外し、理由を記録する。操作注釈を固定した後、別工程として映像上の部品ラベルを作業カタログや `scene-scope.json` のIDに対応付け、同期点を照合する。ログを見て採点用の操作を追加・削除しない。

ひな形の `session_id` と `clock_id` は観測JSONLの先頭行から取得する。SHA-256は `(Get-FileHash -Algorithm SHA256 -LiteralPath $capture).Hash.ToLowerInvariant()` を使い、録画も同様に取得する。注釈者ID、照合範囲、同期条件、ハッシュを記入し、レビュー完了後に `review_status: "reviewed"` を設定する。Token出力を見ずに注釈を作成した場合は `blinded_to_token_outputs: true` と記録する。発話対象、取付不成立、工程の変化は別の所見として時刻と根拠を残す。

## 取得と照合

| 情報 | 現行の取得経路 | 実機での確認 |
|---|---|---|
| 部品・取付点・頭部の位置 | Unityの位置サンプル，操作時のSDKコールバック | 部品IDの一貫性，操作前後のサンプルの有無 |
| 部品姿勢・頭部方向・手の軌跡 | 試行前の `Scene Token → Trial → Record detailed poses (1 Hz)` で追加収録。部品・取付点・頭部はUnity世界座標の姿勢。左右コントローラーはXR追跡原点座標の位置・姿勢 | 録画と照合し，取得頻度・追跡喪失・効果を確認する。二つの座標系を直接重ねない |
| 発話 | 発話開始・終了，WAV，収録中の認識速報，収録後のWhisper | 発話と操作の時刻，聞き取り，指示対象。収録後の認識結果は原観測と別に確認する |
| 操作・工程 | SDKの把持・解放・取付・取外し・活動状態の観測 | 取付不成立とイベント未取得を録画で区別。工程と部品の関係が未取得なら保留として集計 |
| 処理負荷 | 性能CSVのFPS・Unity CPU/GPUサンプル，実験管理のXR表示周期 | 観測開始後のウォームアップを区別。コンポジタの欠落・再投影には別途実測値を使う |

録画照合では，観測IDや推定結果に先立って，録画内の時刻・対象・操作・工程・発話対象を確認する。確認できない場面は不明として残す。Scene Tokenとの照合結果は，元ログに対する復元と，録画を根拠にした観測欠落・誤関連付けに分ける。

初回の単独収録では，元映像を見て記録した把持・解放・取付・取外しを時刻と部品で照合できる。[注釈のひな形](empirical-vr-v1/quest-video-operations.template.json)に映像と収録のSHA-256，時計ID，対応付けの根拠，許容誤差を記入する。`review_windows` には映像を通して確認できた範囲を `start_video_s` と `end_video_s` で記録し，`operations` には `id`，`video_s`，`action`，`object_id` を記録する。次のコマンドで照合し，映像側の未取得とログ側の未照合を別々に確認する。取付通知がない場面を，自動で取付失敗と数えない。

```powershell
python Tools/evaluate_quest_video_observations.py "<observations.jsonl>" "<video>" "<reviewed-reference.json>" "SceneTokenLogs/quest3-video-coverage.json"
```

時計の進み方に差が見られる場合は、`capture_minus_video_s` を `null` にし、映像と収録の両方で同定できる同期点を `clock_anchors` に記録する。各同期点には `video_s` と `capture_s` を指定する。最初と最後の同期点でオフセットと時計の進み方の比を求め、その範囲内の映像を採点する。途中の同期点も指定すると、補正後の誤差が `tolerance_s` を超えた場合に採点を停止する。一定オフセットで照合する場合は従来どおり `capture_minus_video_s` を指定する。

## 終了後の解析

実機操作者は装着、Quest Link入場、録画開始・終了、作業操作を担当する。Codexは収録ファイルの確認、同期と注釈の形式検査、統合解析、共通評価台帳の更新を担当する。映像注釈は独立したレビューとして取得する。

```powershell
python Tools/analyze_quest3_capture.py "<observations.jsonl>" "SceneTokenLogs/quest3-new-trial" --performance "<performance.csv>" --persona "<自動操作側のobservations.jsonl>" --purpose-evaluation
```

映像注釈が揃ったら、リポジトリのルートで次を実行する。解析し直す場合は別の出力先を指定する。

```powershell
python -B Tools/analyze_quest3_capture.py "<observations.jsonl>" "SceneTokenLogs/quest3-human-01-reviewed" --performance "<performance.csv>" --purpose-evaluation --video "<video.mp4>" --video-reference "<reviewed-reference.json>"
```

出力先は新規ディレクトリを指定する。性能CSVや比較ログが未取得なら該当引数を省く。解析はScene Token生成と質問候補の抽出を実行する。`--purpose-evaluation` は位置・操作・工程・取付・詳細姿勢のF/W/R復元を出力し、詳細姿勢を含める場合と省く場合の復元件数・根拠・容量・ローカル処理時間も比較する。観測ギャップを明示した収録では目的別復元比較を保留する。

収録サマリーの `detailed_tracking_cadence` で、部品・頭部・左右コントローラーごとのサンプル数、追跡状態が不明だったサンプル数、サンプル間隔の中央値・最大値を確認できる。長い間隔の原因は録画と元ログで確認する。注釈済みなら同じ解析コマンドに `--video "<video>" --video-reference "<reviewed-reference.json>"` を追加すると、映像由来の操作照合を `video-operation-coverage.json` に出力し、集計を収録サマリーに載せる。Whisper候補の確定は別途行う。

## 別PCでのScene Token受信

受信側で `scene_token_live_preview.py serve --listen <受信PCのIP> --cert <証明書> --key <鍵> --archive-received <新規JSONL>` を起動する。送信側は `scene_token_live_preview.py publish <observations.jsonl> --config <config.json> --server https://<受信PC> --ca <CA証明書> --follow --all-windows`。両端に同じ `SCENE_TOKEN_PREVIEW_SECRET` を設定する。受信ログは `scene_token_live_preview.py replay-archive <受信JSONL> <新規トークンJSON>` で再生できる。途中参加や欠落で先頭からの連続性が成立しない場合は全履歴としての再生を保留する。通常音声と熟練者の承認・提示を含めた二端末での通し検証は別に実行する。

実機検証の区切りは，入場・追跡・通常操作が通り，複数部品と観測できた工程の発話・操作・空間を照合し，欠落と復元の結果を記録した時点とする。取得できなかった工程やデータはそのまま残す。次の反復では実機と疑似環境の差から，観測に必要な範囲，発話の多様性，操作間隔，失敗・やり直しの再現を見直し，再びQuest 3で確認する。

## 研究開発フェーズ

| Phase | 次へ進むための証拠 |
|---|---|
| 1 準備 | 通常起動経路、回帰試験、収録と映像注釈の手順 |
| 2 初回Quest収録 | 新規の人手操作、独立注釈、取得・復元・不足情報の集計 |
| 3 観測と構成の改善 | 初回で観察された不足を対象とした取得・復元・負荷の前後比較 |
| 4 AIと作業状態モデル | 観測・共有知識・推定を区別した実モデル評価、根拠・保留・非AI基準との比較 |
| 5 ペルソナ | 実機の傾向を参考に、役割別の入力制限下で多様な操作が発生することを確認 |
| 6 第2回Quest収録 | 改善後の独立照合と実機・疑似環境の差 |
| 7 目的別構成 | 同じ入力・問い・採点条件で生ログ、索引付きログ、Tokenを比較し、時間範囲・更新周期・根拠・共有知識を評価 |
| 8 遠隔協調統合 | 別端末で双方向音声、Token復元、支援提示と再操作、通信量と遅延を実測 |
| 9 第3回Quest検証 | 対人遠隔協調における音声基準との比較と適用限界 |
| 10 汎用性と指針 | 未使用の工程・環境での検証と、用途に応じた構成指針 |

Phase 7の条件は利用目的と観測結果から決める。各段階の評価には既存の [共通評価台帳](research-evaluation-register.md) を使い、実行日時、環境、コードの版と作業ツリーの状態、条件、コマンド、入力・出力、証拠の種類を記録する。
