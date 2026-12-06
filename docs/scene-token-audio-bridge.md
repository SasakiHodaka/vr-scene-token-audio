# Scene Token生成→意味情報の復元→空間音声制御

既存の音声連携を記録する文書。遮蔽の観測値や鮮度に依存する音声制御は、現行の構成研究の主要評価から外す。

2026-11-17。研究中心は状態・イベント・関係からなるScene Tokenの構成。受信者選択と音声提示はその活用例である。

## 実装した処理系

```text
模擬観測（発話/空間/工程）＋工程カタログ＋明示した発話対象/担当関係
    ↓ Python generate
scene-token-audio/1
  ├─ scene-token-context/1（変更なし：状態/イベント/関係）
  └─ 時間・根拠付きの音声活用関係
    ↓ JSON保存 → Python AudioReceiver → 既存context Receiver
時点ごとの既知情報を復元・鮮度/関係/発話状態を評価
    ↓ scene-token-audio-replay/1（派生ビュー）
Unity SceneTokenAudioReplay（元Token SHA256・セッション・経路・時刻順を確認）
    ↓ SemanticSpatialAudio
SemanticSpatialPolicy → SpatialAudioRendererAdapter → AudioSource
```

今回の接続はファイル再生。PythonとUnityを一つの検証可能な処理系にしたが、Unity内でcontext JSONを直接デコードする実装ではない。contextの復元はPython受信側が担い、Unityはその派生ビューを受信する。マイク・ネットワーク・Questは未接続。

## Tokenから取り出す情報

|情報|保存・復元元|提示への使用|
|---|---|---|
|話者・発話IDとspeaking|context内のaudio状態/イベント|発話終了・unknown時の意味制御解除|
|聞き手・発話対象工程・担当工程|audio拡張の明示関係|聞き手別の作業関連性|
|工程状態|context内のprocess状態と根拠|不明時は制御しない。完了済み担当工程は関連強調しない|
|工程間requires|contextの共通カタログ|同工程または依存する後続工程かを判定|
|遮蔽|context内のspatial既知値|遮蔽減衰・LPFの制御|
|距離|context内のspatial既知値|復元結果として保持。音源の距離減衰は変更しない|
|位置・方向|Unityの音源Transform|維持。Token値で音源を移動しない|
|観測時刻・根拠・有効期限|各cellと拡張関係|未来・古い情報・期限切れを制御に使わない|

従来contextには発話→工程、聞き手→担当工程の関係がない。この不足を隠さず、別版scene-token-audio/1のrelationsとして同じToken封筒に明示情報を追加した。既存context/AVSPのschema・比較結果は置換していない。関係は作者が宣言したsyntheticで、音声認識や意味推定の成果ではない。evidence_idは観測まで追跡するための参照であり、参照先の発話開始通知だけが意味対象を証明するものではない。basisにその限界を残す。

元AVSPの空間情報は単一のpairのみ。exportは1話者×1聞き手に制限し、複数の経路で同じpairを使い回す入力を拒否する。複数聞き手の空間収録を実現したとはしない。

## 復元と欠測規則

- contextは1秒窓。窓末まで発行されないので、再生時刻以下の発行境界にある観測だけを参照する。境界前の未来情報を先取りしない。
- speaking、対象/担当工程状態、遮蔽に既知かつ新鮮なcellが必要。初期値から完了・発話・遮蔽を補わない。
- 今回のmax_ageは3秒。必要cellの観測時刻＋3秒と関係の期限の最小値を制御期限にする。係数は実装初期値であり知覚実験による決定ではない。
- 関係がない・複数候補・範囲外・未来の根拠なら選択しない/入力を拒否する。終了通知では強調を解除する。Unityは再生時刻の経過分を差し引き、古いフレームの再適用で期限を延長しない。
- 無効ビューは以前の意味制御も解除し、現在のUnity空間観測で通常提示する。ネットワーク欠落や多時計同期の復旧アルゴリズムではない。
- 表示条件は従来通り通常/一律/意味依存。話者位置・spatialBlend・距離減衰は変えない。

## 実行・プレビュー

採用入力はdocs/fixtures/audio-bridge-source-v1.json。生成器はTools/make_audio_bridge_fixture.py。採用Token/派生ビュー/Python測定値はAssets/Tests/Fixtures/AudioBridge/{token,replay,report}.json。自動試験もこのPython生成物を読み、C#で期待値通りのJSONを作って代用しない。

再生成は既存出力を上書きしない新しいディレクトリを指定する。

```powershell
python Tools/scene_token_audio_bridge.py docs/fixtures/audio-bridge-source-v1.json SceneTokenLogs/audio-bridge-new
python -m unittest discover -s Tools/tests -p 'test_*.py'
powershell -NoProfile -ExecutionPolicy Bypass -File Tools/Run-UnityTests.ps1
```

UnityのScene Token Audio > Create Token Connected Audio Previewで専用シーンを生成する。TokenとビューのTextAssetを自動設定しPlay時に再生する。InspectorのspeechClipへ使用許可のある録音を指定すると音でも確認できる。t=1は発話中、t=2は終了、t=3は欠測、t=4は回復、t=6は関係期限切れ。手動ラベルのSubmit操作は接続版では表示しない。

## 客観評価と解釈

Python試験はTokenの工程状態・依存関係・遮蔽を書き換える/欠落させると復元結果が変わること、破損state拒否、時刻境界、終了/欠測/回復/鮮度/関係期限を検査する。Unity試験は同じ生成物を読み、音量・LPF制御まで到達すること、元音量への復帰、位置と距離減衰の維持、異なるTokenハッシュ/経路/順序/根拠欠落の拒否を検査する。

データ量はToken 15,102 bytes、派生ビュー3,783 bytes（8時点）。別々の処理境界の量であり、両方送るなら合計18,885 bytes。圧縮率や通信削減を意味しない。採用Python測定は生成1.3507ms、復元器構築1.4044ms、8時点復元0.1815ms、構築＋8時点復元30反復中央値1.48325ms。ローカルの短い模擬セッション全体の処理で、I/O・窓待ち・通信・Unity負荷・実時間遅延は含まない。Unityのload/apply時間は試験時にLogs/audio-bridge-unity.jsonへ別保存する。

これで「Tokenを介して必要な制御情報を復元し、音響へ反映できる」ことを機能検証できる。Token形式が索引付きログより優れるか、関連性ラベルが現実に正しいか、人の発話理解が改善するかは別の研究課題。関係情報の入力が必要だった事実自体を、Scene Tokenに必要な情報構成の検討へ戻す。音響機能追加や受信者選択を主目的へ置き換えない。

SHA256はファイルの組み合わせ間違いを検出するもので、改ざん認証やPythonの復元計算の独立証明ではない。UnityはPython派生ビューを信頼するローカル境界。直接contextデコード・実通信・独立注釈・実音声/Quest/参加者評価は今後の対象。

## 今回の検証結果

Python全92/92（新規8）、Unity EditMode69/69、PlayMode15/15（新規3）成功。Unity結果XMLはLogs/editmode-results.xmlとplaymode-results.xml。Python生成物を使ったPlayMode試験で実際のRenderer音量が0.5×0.8=0.4へ変化し、欠測/終了/期限切れで通常の0.5×0.2=0.1へ戻ることを確認した。通常実行のUnityはライセンス取得に失敗したため、前回同様の承認された環境で再実行した。

Unityで今回1回測ったロードは2.2427ms、最後の適用0.0001ms。短い1ケースの単発計測で、性能比較や統計的な保証ではない。保存先はLogs/audio-bridge-unity.jsonとEvaluation/audio-bridge-v1/validation.json。バッチモードで専用Builderを実行し、Assets/Scenes/TokenConnectedAudioPreview.unityを生成済み（終了コード0）。生成と自動検証を実施したが、人による音の聴取確認はしていない。

