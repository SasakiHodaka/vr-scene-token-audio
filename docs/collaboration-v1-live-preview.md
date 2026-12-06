# Scene Token v1の逐次送信とPCプレビュー

別PCとQuest Linkを使う次の試験は[統合試験の確認項目](collaboration-v1-pcvr-trial.md)を参照。

Unityの既存レコーダーが追記する観測JSONLをPythonの送信プロセスが読み、確定した最新区間をScene Token v1としてPOSTする。PC側は区間を検証・復元し、既存の作業プレビューを更新する。音声や助言の配信はこの経路とは独立した実装項目。

```mermaid
flowchart LR
    U["Unityレコーダー"] -->|"追記する観測JSONL"| P["確定済み区間を選ぶ"]
    P -->|"Scene Token v1"| H["PC側HTTP受信・検証"]
    H -->|"最新区間を復元"| V["PC状況表示"]
    H -.->|"保存区間を使う別経路"| A["構造化助言の検証"]
```

送信は次の区間の観測が得られてから確定済み区間を送る。セッション終了時には最終区間も送る。受信側は同じセッションと時計の新しい区間を採用し、遅着した古い区間による上書きを防ぐ。同一区間の同一ペイロードは再送として受理し、内容が異なる場合は拒否する。画面は最新区間のみで復元する。区間の全履歴を必要とする問いでは、履歴がそろっていない場合に保留する。PCブラウザは1秒ごとに再読込する。

## 使い方

PowerShellの送信側と受信側に同じ `SCENE_TOKEN_PREVIEW_SECRET` を設定する。受信を先に起動し、ブラウザでローカルのポート8765を開く。追記中のファイルでは `--follow` を指定する。

```powershell
python -B Tools/scene_token_live_preview.py serve
python -B Tools/scene_token_live_preview.py publish <観測JSONL> --config docs/fixtures/unity-observation-v1/automation-config.json --follow
```

保存済み自動取得ログを2回に分けて追記した試験で、HTTP受信から初期画面と最終画面の更新、最終区間の既存プレビューとの一致、認証のないPOSTの拒否を確認した。最終区間JSONは13,122 B。これは観測1区間のペイロードで、双方向通信の総量やネットワーク遅延の測定値ではない。 [ローカル試験結果](../SceneTokenLogs/collaboration-v1/live-preview/validation.json)

通常のWindowsユーザー環境ではUnity Editorが起動し、EditMode 69件、PlayMode 19件が合格した。PlayModeのレコーダーが新規取得した23観測から6区間を生成し、v1との往復一致を確認した。作者設定の照会はF 15/15、W 12/15、R 6/8、誤断定0件。新規取得ログを2回に分けて再生したHTTP試験も成功し、最終区間は13,137 Bだった。 [新規自動取得の復元結果](../SceneTokenLogs/collaboration-v1/unity-recheck/capture/report.json) ・ [HTTP再試験](../SceneTokenLogs/collaboration-v1/unity-recheck/live-preview/validation.json)

## 別PCで使う接続

熟練者側PCで、接続先ホスト名またはIPに対応した証明書と秘密鍵を指定して受信を開始する。送信PCには受信用証明書を発行したCAを設定する。両PCの送信・受信プロセスで同じランダムな `SCENE_TOKEN_PREVIEW_SECRET` を設定する。ブラウザはHTTPSで開き、ユーザー名 `viewer` と同じ共有シークレットで認証する。

```powershell
# Expert PC
python -B Tools/scene_token_live_preview.py serve --listen <expert-PC-IPv4> --cert <certificate.pem> --key <private-key.pem>

# Unity host PC
python -B Tools/scene_token_live_preview.py publish <observations.jsonl> --config docs/fixtures/unity-observation-v1/live-config-template.json --follow --server https://<expert-hostname>:8765 --ca <trusted-CA.pem>
```

これはUnityホストPCが自分の観測ファイルを読める構成向け。Quest単体のAndroidビルドから送出する経路は未接続。ネットワークに出す受信はTLSを必須とし、送信側で証明書と接続先名を検証する。一時エラー時は最大3回同じデータを送る。標準出力の `payload_bytes` は1送信分のJSON、`delivery_round_trip_ms` は受信応答までの往復時間で、再試行待ちも含む。片道の遅延や機器間の時刻同期を表す値ではない。

新規Unity自動取得ログを使い、同一PCの別プロセス間でHTTPS配送、ブラウザの認証、未信頼証明書の拒否を確認した。別のローカル試験では、最初の応答を503にし、同一ペイロードを再送して204で完了したことを確認した。実際の別PC相互接続は未検証。 [HTTPS試験](../SceneTokenLogs/collaboration-v1/tls-smoke/validation.json) ・ [再送試験](../SceneTokenLogs/collaboration-v1/tls-smoke/retry.json)

## QuestとPhotonの確認

Unity付属ADBのデバイス一覧は空だった。接続済みのQuestを確認できないため、人による組立、実SDKの完了通知、発話との対応は未収録。実操作側の `Drone Training Capture.unity` では `FusionVoiceClient` とレコーダー参照を確認した。Voiceコンポーネントのシーン上の接続と、両端末が実行時に同じVoiceセッションに参加して音声を送受信できることは別の検証項目。今回のToken配送は独立したHTTPS経路を使う。通常会話・加工用助言・緊急音声の分離は実際のVoice接続確認後に照合する。 [取得経路と明示マーカー](unity-observation-integration.md)

## 助言内容の照合

LLMの応答には、本文と支援方式に加え、工程ID・状態・状態根拠IDを持つ `claim` を要求する。構造化された主張はTokenの状態と完全一致を確認し、本文で明示的に状態を断定する代表表現も照合する。正しい根拠IDと構造化主張を付けたまま、未開始工程を「完了済み」と書く元の負例は保留となった。日本語の既知表現に対する検査なので、本文の言い換えなどは提示前のレビューで扱う。v1 Schemaは維持した。

Unityの実VR機器とPCの別端末接続、通話、端末時刻同期、新規の人による観測は未検証。LLM側は外部APIの認証情報が見つからず、ローカルCLIも未ログイン。別モデルの採点・再現性評価は未実施。
