# GPT-5.4 miniによる意味推論の小規模試験

OpenAI Chat Completionsの `https://api.openai.com/v1/chat/completions` を使用する。モデルは `gpt-5.4-mini-2026-03-17` に固定する。Chat Completionsと構造化出力への対応は公式モデルページで確認済み。最初の条件はJSONオブジェクト、`reasoning_effort=none`、`max_completion_tokens=256`。温度は送信せず、他の条件と同じ提供元既定値を使用する。モデルの利用権限と実サーバー応答はキー設定後に確認する。

- [GPT-5.4 miniの固定版・対応API・料金](https://developers.openai.com/api/docs/models/gpt-5.4-mini)
- [Chat Completionsのパラメータ](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)

## 設定と初回実行

Codexを起動するPowerShellで `SCENE_TOKEN_MODEL_API_KEY` を設定する。既存セッションの環境にキーが引き継がれない場合は、設定したPowerShellから新たに起動する。会話、追跡ファイル、コマンド引数にはキーを記載しない。

```powershell
$secret = Read-Host 'OpenAI API Key' -AsSecureString
$env:SCENE_TOKEN_MODEL_API_KEY = [System.Net.NetworkCredential]::new('', $secret).Password
Remove-Variable secret
```

次は合成の一発話だけを指定し、接続確認1回と全情報・目的別の推論各1回を実行する。評価用正解は採点時にだけ使う。実行前に出力ディレクトリを作成し、ファイル名が既存のものと重ならないようにする。

```powershell
$modelUrl = 'https://api.openai.com/v1/chat/completions'
$modelId = 'gpt-5.4-mini-2026-03-17'
$f = 'docs/fixtures/semantic-grounding-v2'
$out = 'SceneTokenLogs/gpt54-mini-pilot-20261206'
New-Item -ItemType Directory -Path $out -Force | Out-Null
python -B Tools/evaluate_scene_token_semantics.py "$f/observations.jsonl" "$f/design.json" "$out/openai-reference-pilot.json" --knowledge "$f/knowledge.json" --model-url $modelUrl --model $modelId --probe --reasoning-effort none --max-completion-tokens 256 --compare-context --condition model_full_context --condition model_target_context --utterance reference
```

接続確認だけを分ける場合は `python -B Tools/scene_token_model_http.py --url $modelUrl --model $modelId --probe`。小規模試験のJSONには要求モデル、応答モデル、推論パラメータ、プロンプトと入力Token、応答と終了理由、照会時点、処理時間、API使用量、観測根拠の妥当性を保存する。接続確認の使用量も別途記録し、合算する。予算判断には実応答の `prompt_tokens`、`completion_tokens`、キャッシュされた入力分を使用する。

## 比較条件と進行状況

全情報条件と目的別条件の両方で、発話終了までに受信した観測から既存の生成・投影を利用する。文字起こしが遅れた場合の観測はモデルの根拠に加えない。モデルは意図と対象の候補を返し、対象と結び付く観測の実在、発話の観測ID、撤回・更新された関係の版を検査する。モデルの回答から観測事実を追加しない。

初回の実測使用量を確認した後に、既存の合成15件とUnity自動操作4件への展開、関係・共有知識・時刻などの除去比較へ進む。Unityの自動操作入力は作業者が許可した試験データを使う。音声波形は別課題。

実AIペルソナは既存の `run_fusion_persona_session.py --model-url … --model …` を利用できる。実モデルの入出力と料金を確認してから、分離Fusion環境で試行する。Unity実測の成否とSDK工程状態を採点に用いる。Questの新規収録が得られた場合はPhase 2を優先する。

今回のセッションでは `SCENE_TOKEN_MODEL_API_KEY` が未設定で、実API呼び出しは行っていない。ループバックの合成応答で、指定モデルID・推論設定の送信、接続確認と本試験の使用量の記録、存在しない根拠の拒否、入力範囲の差を検証した。模擬用JSONに記録される使用量はテスト値。
