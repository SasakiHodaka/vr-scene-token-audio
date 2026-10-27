# 作業状態と工程依存関係に基づく音声提示

新しい研究仕様です。従来の3方式・遮蔽補償とは別に受信者選択を実装しています。

## 工程モデル

初期構成は以下の設計案です。実際の作業手順と照合して確定します。

|ID|工程|担当|前提工程|
|---|---|---|---|
|frame|機体フレーム組み立て|A|なし|
|motors|モーター取り付け|A|frame|
|controller|制御基板取り付け|B|frame|
|wiring|配線|B|motors, controller|
|propellers|プロペラ取り付け|A|motors|
|safety|安全確認|C|wiring, propellers|
|power|通電確認|C|safety|
|operation|動作確認|C|power|

各工程はPending / InProgress / Completed / Blockedと担当者を保持します。未知の参照・重複ID・循環を拒否します。依存辺の実行時編集は未対応で、新モデルを構築して検証します。

`DependencySceneToken`は発話ID、話者ID、対象工程、意図、状態変化の有無と前後状態、重要度を保持します。距離・方向・時刻などは内包する`spatialObservation`（既存SceneToken）で表現します。初期実験の意味ラベルは実験者が与えます。既存Serializer / Transport / CSVは新Tokenには未対応です。

## 5方式の操作的定義

|方式|強調対象|
|---|---|
|Baseline|選択なし。通常の3D AudioSourceを維持|
|Priority|重要度0.6以上なら話者以外の全参加者|
|Task-Aware|対象工程がInProgressの場合、その現在の担当者|
|Dependency|対象工程から到達可能な全後続工程の担当者。進捗・状態変化は使わない|
|Proposed|実際の状態変化がある場合の後続工程担当者。通常は完了済み工程を除外。Blockedへの変化、Completedからの差し戻しでは完了済み工程も再確認対象|

話者自身、未割当、参加者以外は選択しません。提案手法には対象工程自体の担当者を含めません。状態変化のない警告・要求は現ルールでは選択されず、見逃しとして評価します。意図は記録しますが現ルールの分岐には使いません。

現ルールは保守的な到達可能性判定です。前提条件の充足による伝播停止、変更内容ごとの影響範囲、同工程内の連携は未実装です。選択結果を正解ラベルとは扱いません。

## Unityでの接続

聞き手ごとに`DependencyAudioExperiment`を配置し、`listenerId`をA / B / C、`routes`に発話者IDとそのローカル再生用AudioSourceを設定します。AudioSourceは3D空間音声とし、通常音量に余裕を持たせます（例0.5）。強調倍率は初期値1.5、volumeの上限は1なので、元音量1なら差は出ません。

```csharp
experiment.Submit(new DependencySceneToken {
    utteranceId = "u1", speakerId = "A", targetProcessId = "motors",
    intent = SpeechIntent.Completion, priority = 0.7f,
    hasStateChange = true, before = ProcessState.Pending, after = ProcessState.Completed
});
experiment.Assign("wiring", "C"); // 発話中も再判定
experiment.EndUtterance("u1"); // 発話終了時に必ず呼ぶ
```

Submitは変化前の状態を検証してモデルを更新します。状態だけの変更にはSetProcessStateを使います。TokenはSubmit後に変更せず、イベントはUnityメインスレッドで渡します。実際の作業操作・Voiceとの接続は今後の作業です。

同時発話は発話ID別に保持し、話者ごとに強調します。同一音源への倍率は累積しません。毎フレームと状態・担当変更時に再判定します。LatestRecipientsは全発話の選択集合の和集合です。発話単位の評価にはRecipientSelector.Selectを使います。

非対象者には通常音声を維持し、発話終了・無効化時に音量を復元します。同じ音源への旧SpatialAudioRendererAdapterや別の音量制御の併用は非対応です。音量平滑化は未実装で急な切替の聴取確認も未実施です。

LatestSelectionMsは全アクティブ発話の選択・適用予約のCPU時間で、元音量復元・DSP・通信・認識を含みません。アルゴリズム比較ではSelectだけを計時します。
