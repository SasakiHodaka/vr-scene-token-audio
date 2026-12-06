# 意味理解・作業状態・Unityペルソナの検証

2026-12-06 JST。Windows、Python 3.14.5、Unity 6000.0.58f2。研究・Fusionの既存作業ツリーを使用。Unityは元プロジェクトとは別のローカルコピーで実行した。成果物は `SceneTokenLogs/semantic-persona-20261206/`。記録時点で新規Quest収録は未取得。

## Unity物理試験

Pythonは可視候補を選択し、Fusion SDKの把持、解放、取付結果を受け取る。第1試行で、把持されていないときUnityが空文字を返すため、Pythonが次の把持へ進まないことを確認した。空文字を未把持として扱うよう修正し、同じ条件を再実行した。また、複数の取付口属性を目標順として与え、Unityが取付成功を観測した場合だけ次へ進める設定を追加した。

| 実行 | 対象 | Unityでの結果 | 観測・Token |
|---|---|---|---|
| `fusion-retry` | 4部品、初回位置を0.25 mずらす | 4件の取付不成立。再操作0 | 2,446観測・18 Token |
| `fusion-retry-fixed` | 同じ設定、未把持判定を修正 | 初回の取付不成立4件、位置調整後の取付成功4件。Drone Assemblyが未開始から開始へ | 3,795観測・33 Token |
| `fusion-goals` | 属性で指定した2つの順次目標 | 初回の取付不成立2件、確認質問2回、再操作の取付成功2件、目標2/2 | 2,339観測・17 Token |

2目標は同じDrone Assembly工程内の作業目標で、異なるSDK工程の完遂は未検証。故意の位置ずれを使う試験のため、成功率を人間の自然な再操作能力として扱わない。試行の正解はUnityの取付結果とコールバックで、ペルソナの入力に評価用の正解表を与えていない。1エピソードに複数の物理試行がある場合は、観測対象IDと実試行数で対応付ける。

## 意味推論の比較

既存の発話投影と外部モデル接続を用い、採点用の意図・対象・必須根拠のリストをモデル入力から分離した。文字起こしのみと、空間・操作・工程・関係を含む条件を比較できる。モデル指定時の文字起こし条件は意図のみを分類し、文脈条件は既存の根拠付き候補推論へフォールバックする。モデルが推論する範囲は条件ごとに記録する。音響特徴は今回の入力に含めていない。

| 証拠 | 文字起こしのみ | 作業文脈あり |
|---|---|---|
| 合成の言い換え・曖昧性を含む4問 | 意図3/4。対象の正答0、適切な保留2、情報不足2 | 意図3/4。対象の正答1、適切な保留2、情報不足1。正答の必須根拠を保持 |
| Unityで把持を確認した4問 | 意図4/4。対象の正答0、情報不足4 | 意図4/4。対象の正答4、誤答0、必須根拠4/4 |

Unity側の対象正解は把持指示への物理コールバックから取得。発話意図は試験設定に基づく。自動操作の同種の問い4件であり、人間の自由発話への精度は未測定。合成の未知表現1件は作業文脈が揃っても既存規則が意図を認識できず、次のモデル比較の対象にする。外部モデルを模した試験で、候補に紐付かない観測IDを拒否した。実モデルの呼び出しは接続設定待ち。

## World ModelとScene Token

既存の観測リデューサーと時点復元を再利用し、現在状態・対象関係・操作履歴をWorld Modelの観測層、版付き工程カタログ・別途指定する作業知識を共有知識層、次工程と発話の解釈を候補層として出力する。Scene Tokenは選んだ時点と利用目的に応じて伝える部分を表現する。観測ギャップ時は履歴から最後に観測した値を示し、最新状態と候補は確定しない。

合成の前提工程を用い、初期の後続工程 `check-panel` は `blocked`、前提の完了観測後は `eligible_candidate`。候補が変わっても後続工程の観測状態は `not_started` のままである。候補と実行可能性の一致は、別の実行操作・独立ラベルを用いて検証する。

## 再現と実モデル設定

```powershell
$f = 'docs/fixtures/semantic-grounding-v1'
$out = 'SceneTokenLogs/semantic-persona-reproduction'
New-Item -ItemType Directory -Path $out
python -B Tools/evaluate_scene_token_semantics.py "$f/observations.jsonl" "$f/design.json" "$out/rules.json"
python -B Tools/scene_token_world_state.py "$f/observations.jsonl" "$f/config.json" "$out/world.json" --at 3
python -B -m unittest discover -s Tools/tests -q
```

利用可能なChat Completions互換の **完全なエンドポイントURL**（例 `http://127.0.0.1:11434/v1/chat/completions`）、実際に提供される **モデルID・版**、必要に応じて環境変数 `SCENE_TOKEN_MODEL_API_KEY` を設定する。同じ評価コマンドに `--model-url <URL> --model <モデルID>` を追加し、結果出力は新しいファイル名にする。合成データから始める。外部共有を許可された観測だけを送信し、出力にモデルへの入力と応答が含まれるため研究データとして管理する。

Unityの再現は `Tools/run_fusion_persona_session.py <Unity.exe> <実行用Fusionプロジェクト> <新規出力先> --persona <設定JSON>`。二試験の設定は `fusion-retry-profile.json` と `fusion-goals-profile.json`。開いている通常収録プロジェクトとは別のコピーで実行する。Phase 2は [既存手順](quest3-validation-phase.md) で新規Questの映像・ログを収録して照合する。別PCは同手順のCA・受信アドレス・両端の共有試験シークレットが必要。
