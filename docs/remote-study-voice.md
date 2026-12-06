# VR・PC遠隔音声

実操作側のRemoteStudyVoiceは、Photon Voiceの2人用ルームで通常音声と緊急音声を送受信する。作業文脈は既存のScene Tokenライブ受信経路から取得する。加工用の助言はPC内のWAVとして扱う。

## Unityへの配置と端末設定

1. 実操作プロジェクトを開き、実験用シーンに `GameObject > Scene Token > Remote Voice (PC)` または `Remote Voice (Quest)` を追加する。メニューがVoiceクライアント、Recorder、Speaker Prefabを設定する。既存の作業シーンにはソースの導入のみを行っているため、実験用コピーへ配置してからパッケージ化する。
2. 承認済みのPhoton Voiceアプリ設定を両端末に適用し、同一リージョンとアプリ版を選ぶ。2人は推測困難な同じ32桁のGUIDをルームコードに使う。部屋は一覧に表示されない。参加者の本人性は研究セッション側で確認する。
3. 実験用の設定を各端末の `Application.persistentDataPath/scene-token-voice.json` に置く。PCではアクセストークンを環境変数 `SCENE_TOKEN_PREVIEW_SECRET` からも読める。接続情報や秘密値をシーン、ビルド素材、Gitに保存しない。
4. PCではEditorのパネルから入室し、Hold to talk、Hold for urgent voice、Record adviceを操作する。Questの初期割当は左コントローラーYで入退室、Xを押し続けて通常通話。割当が作業と競合する場合はQuest操作をオフにし、既存UIからJoin、Leave、SetConversationを呼ぶ。
5. 空間音声を使う実験シーンでは、相手の対応位置をRemote Audio Anchor、聞き手の位置をListenerに割り当てる。遮蔽物レイヤーも設定する。未割当の場合の通常音声は2D。

端末設定のキーは `roomCode`、`localActorId`、`remoteActorId`、`contextServerOrigin`、`contextSecret`。Actor IDは実際の観測と一致させる。ルームコードと秘密値を設定する相手を参加者に限定する。

## Scene Tokenから通常音声へ

観測JSONLを既存の `Tools/scene_token_live_preview.py publish … --follow` で受信サーバーへ送る。別端末から接続する受信サーバーは信頼済みの証明書によるHTTPSを使う。手順は[ライブ表示の構成](collaboration-v1-live-preview.md)を参照する。

Unityは既存受信サーバーの認証付き `GET /audio-context` を取得する。対象・担当・前提とその根拠、対象話者の発話開始、最新の発話状態を受信したTokenから照合する。文脈が曖昧、期限切れ、欠落中、または発話終了の場合は文脈を解除する。再生中の遮蔽はUnity内の実験用レイヤーから取得する。

この経路はサーバー受理後の短い有効期限をリクエスト開始から数える。観測取得からサーバー到達までに要した遅延はその期限に含まれないため、遅延測定では別計測する。同じVoiceルーム内の時刻換算APIも利用できる。Photonの推定値を用いるため、再接続をまたいだ時計の対応と同期誤差は別途評価する。

## 緊急音声と加工用の助言

- 緊急音声はPCから明示指定し、専用Recorderを優先する。受信時は2D再生し、再生中の通常音声をミュートする。
- 加工用の助言は最大30秒、PC内の `SceneTokenAdvice` にPCM16 WAVとして保存する。通常通話の受信は続く。加工収録中はPCの通常送話を停止し、緊急操作で編集中の録音を破棄する。
- `Tools/scene_token_recorded_advice.py` にWAV、対応する受信Token、発話ID、支援方式を渡す。登録した文字起こしコマンドは標準入力からWAVを受け、UTF-8の文字列を返す。モデルコマンドはタスクJSONを受け、候補JSONを返す。既存の根拠照合を通過した出力も、熟練者のレビュー候補として扱う。

```powershell
python Tools/scene_token_recorded_advice.py advice.wav token.json S01 hint review.json --asr-command <ASR adapter> --model-command <model adapter>
```

実際に使うASR・モデルの選定と接続設定が必要。外部へ音声を送るアダプターを使う場合は研究の収録・送信条件に従う。端末間のマイク競合、音声の配送、緊急切替時間、実SDKの工程完了通知と独立した操作記録の照合は実機検証で確認する。
