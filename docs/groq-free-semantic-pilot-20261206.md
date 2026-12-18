# Groq FreeとOllamaの接続・評価手順

現行の実モデル評価はGroq Freeの `openai/gpt-oss-120b` を使用する。Chat Completionsエンドポイントは `https://api.groq.com/openai/v1/chat/completions`。GPT-OSS-120Bの推論強度は `low`、`medium`、`high`。初回は `low`、JSONオブジェクト応答、最大完了512トークンで実行し、推論文の返送は無効にする。応答モデルと、返る場合はシステムフィンガープリントを保存する。モデルIDは指定するが、APIが個別の固定版を返さない場合はバックエンド版を確定できない。

[Groqモデル仕様](https://console.groq.com/docs/model/openai/gpt-oss-120b) · [推論設定](https://console.groq.com/docs/reasoning) · [OpenAI互換仕様](https://console.groq.com/docs/openai)

## Free枠の確認

ドキュメント掲載のこのモデルのFree枠は30リクエスト/分、1,000リクエスト/日、8,000トークン/分、200,000トークン/日。Groqの組織単位で適用されるため、実行前に使用する組織がFreeプランであることと、ダッシュボードの実際の上限を確認する。ローカル台帳は同じファイルを使う試行の送信要求を予約し、分・24時間の上限を検査する。入力はUTF-8バイト数に基づく保守的推定と出力上限で予約し、成功応答で使用量が得られたら予約を実測値に更新する。失敗時や使用量が得られない場合は予約値を維持する。プロバイダーが返す残量を確認し、429で同じ実行内の追加送信を停止する。他端末・他アプリの利用量や請求プランそのものは、この台帳から確認できない。別プロバイダーへの自動切替は行わない。

[Free枠・組織別制限](https://console.groq.com/docs/rate-limits) · [組織の利用上限](https://console.groq.com/settings/limits)

## 接続と最初の評価

Free組織のキーを設定したPowerShellからCodexを起動する。会話、実験ログ、引数、リポジトリにキーを貼らない。

```powershell
$secret = Read-Host 'Groq API Key' -AsSecureString
$env:SCENE_TOKEN_MODEL_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
Remove-Variable secret
```

初回は下記の小さな合成1発話で、接続確認1回と全情報・目的別Tokenの各1推論を行う。条件間でモデルと推論設定を揃え、正解は採点だけで使う。キー設定と実接続はまだ確認できていない。

```powershell
$url = 'https://api.groq.com/openai/v1/chat/completions'
$model = 'openai/gpt-oss-120b'
$fixture = 'docs/fixtures/semantic-grounding-groq-pilot'
$out = 'SceneTokenLogs/groq-free-pilot-20261206'
New-Item -ItemType Directory -Path $out -Force | Out-Null
$ledger = "$out/free-usage.sqlite"
python -B Tools/evaluate_scene_token_semantics.py "$fixture/observations.jsonl" "$fixture/design.json" "$out/groq-pilot.json" --model-url $url --model $model --groq-free-ledger $ledger --groq-wait --reasoning-effort low --max-completion-tokens 512 --probe --compare-context --condition model_full_context --condition model_target_context --utterance mount
```

接続だけを確認する場合は `python -B Tools/scene_token_model_http.py --url $url --model $model --groq-free-ledger $ledger --probe` を使う。上のパイロットにも接続確認が含まれるので、両コマンドを連続で実行する必要はない。 `--groq-wait` はローカルの分間予約に空きが出るまで最大61秒待つ。プロバイダーの429を再試行する設定ではない。報告JSONはモデル・推論設定・要求と応答・処理時間・API使用量・制限ヘッダーを保持する。本試験に進む前に実測トークン数と組織側の残量を確認する。

初心者・熟練者ペルソナは、既存の `Tools/run_fusion_persona_session.py` に `--model-url $url --model $model --groq-free-ledger $ledger` を付ける。分離Unityと短い試行から開始し、`model-calls.jsonl` とUnityの物理結果を照合する。同じ台帳を継続使用する。長い全情報入力は1件でも分あたりの推定上限を超え得る。大きい試行には、目的別の短い入力か明示的なOllama切り替えを使う。実モデルの意味推論、World Modelとの連携、Unityペルソナは実接続後に評価する。

## Ollamaへの明示切り替え

ローカルにOllamaを用意し、たとえば `ollama pull qwen3:4b` でローカルモデルを取得する。前述の評価またはペルソナコマンドのモデル設定を `--model-url http://127.0.0.1:11434/v1/chat/completions --model qwen3:4b --ollama` に差し替え、Groq台帳、`--groq-wait`、`--reasoning-effort` を省く。ループバックへのAPIリクエストにはクラウドのキーを付けない。実験時はOllamaの版、モデルタグとダイジェストを記録する。今回のPCでOllama実行やUnity併用時の速度は未検証。

[OllamaのOpenAI互換API](https://docs.ollama.com/api/openai-compatibility)
