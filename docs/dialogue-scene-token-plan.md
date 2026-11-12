# 対話中心のScene Token：構成変更と基盤調査

更新：2026-11-12

## 今回のユーザー指定

研究の主題を「対話を中心としたScene Tokenの構成と評価」とする。初心者がQuest 3でドローンを組み立て、PC側の熟練者が対話で支援する。習熟度別フィードバックはScene Tokenの有用性を確認する応用機能とする。既存ドローン組立シーンを開発の基盤とする。

主情報は対話、補助情報は対象物・位置・操作・工程。共通時刻とIDで関連付ける。仮ログによる生成・復元を先行する。初期段階では定型発話イベントとルールを利用し、高度な音声認識や習熟度の自動推定は必須としない。

## ローカルソースの一次調査

調査対象：`C:\Users\acd-pc67\scene-token-source-audit`。これは調査用ソースであり、現在Unityで実行しているプロジェクトと同一であることは未確認。

- `Assets/Training/Scripts/Learning/LearningParticipant.cs`：作業台の生成に`Runner.Spawn`、参加者登録に`Runner.SetPlayerObject`を使用。学習者IDと工程管理を関連付けている。
- `Assets/Training/Scripts/Learning/ActivityTemplates/ActivityMagnetStructureAttachment.cs`：取付・取外しをリスナーで検出し、`Object.HasStateAuthority`の条件下で進捗を更新する。操作ログの接続候補。
- `Assets/Training/Scripts/Learning/LearnerActivityTracker.cs`：学習者IDや工程状態がネットワーク化されている。
- `Assets/Training/Scripts/DroneControl.cs`：`NetworkBehaviour`を継承し、ネットワーク状態・権限判定を使用する。
- `Assets/Photon/Fusion/Runtime/FusionBootstrap.cs`：GUIDで部屋名を生成するコードと`SessionName`設定がある。ただし実際のシーンがこの起動経路を使うかは未確認。
- `Assets/Photon/FusionAddons/ConnectionManager/Scripts/ConnectionManager.cs`：`roomName`を`SessionName`へ設定する別経路がある。

この調査では、各端末が異なる部屋に入る原因、描画異常の原因、実機での安定性を確定していない。ユーザーID・学習者ID・セッション名を混同しない。

## 実装方針と次の確認

Fusion削除は直ちに行わない。組立・工程管理にも依存があるため、まず1人で動く既存構成を確保し、観測アダプタを追加する。複数VR端末の同期機能は今回の必須要件から外す。

1. 実際に使用するUnityプロジェクト、シーン、起動処理を特定する。無変更の1人実行を基準として記録し、Unity負荷とQuest Linkを切り分ける。
2. 既存の仮ログ・生成コードを確認し、発話ID、応答先ID、対象部品ID、操作イベントID、工程IDと時刻の関連を保持する最小試作を作る。自動生成の対応関係と人による正解ラベルは区別する。
3. 把持・取付・工程変更を観測する。操作主体とログ観測者を区別し、描画時の再通知によるイベント重複を防ぐ。
4. PC側でTokenから発話と作業状況の対応を復元する。音声・映像の共有方式とToken転送方式は、実行構成を確認してから選定する。
5. 事前設定した習熟度に応じた支援候補を熟練者へ提示する。

## マイルストーンと評価

①既存シーンの1人動作確保、②遠隔対話環境、③共通時刻での観測ログ、④Scene Token生成・復元、⑤習熟度別支援、⑥定量評価。仮ログ試作は①〜③を待たずに先行する。

対話のみとの比較では作業情報追加の効果を測る。同じ情報を持つ個別ログとの比較では表現構造の効果を測る。情報保持、発話と操作等の関係再現、シリアライズ後のバイト数、生成・復元時間を主評価とし、支援選択精度は補助評価とする。比較時は情報範囲と符号化・圧縮条件を揃え、処理時間には集約待ち時間も区別して記録する。

## 今回の到達点

方針の保存とソースの一次調査まで。実装・シーン変更・Unity実行・Quest実機検証は未実施。既存試作は維持し、今回の調査を実機動作確認や研究効果の実証とは扱わない。
