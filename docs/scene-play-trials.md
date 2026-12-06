# Playで始める採点・教育シーン

Unity 6000.0.58f2のFusionプロジェクトで次のシーンを開く。従来の取得シーンから作った共通構成で、元のDrone Training.unityを変更していない。

| シーン | 動作 |
|---|---|
| Assets/Training/Scene/Drone Assessment.unity | 支援なし。作業・発話・結果を記録する。 |
| Assets/Training/Scene/Drone Education.unity | 提案手法の一人・全自動。監視画面は閲覧専用。確認済みの作業対応を見つけた場合に支援する。 |

Quest Linkを接続し、シーンを開いてPlayする。収録とマイク入力は自動で始まる。教育シーンのヒントと、作業対応表が未登録の場合の案内は画面左上に表示される。監視画面の認証は管理画面から確認できるが、Questで作業するだけなら操作不要。

## 教育の初回設定

SDKから実行中の工程名・状態、部品・取付点の識別子と階層、接続状態を取得する。SDKの接続点や互換性だけでは、すべての工程で研究者の意図した部品と取付先の組を確定できない。案内を出す工程は、最初に現物で照合した対応をFusionのプロジェクト直下（Assetsと同じ階層）の SceneTokenResearchCatalog.json に登録する。

1. 採点または教育シーンで通常の作業開始まで進み、終了後にログフォルダーの scene-scope.json を開く。
2. entitiesの activity の name、part と attachment-point の path を、現物を見て対応付ける。例のファイルをコピーして、確認した値のみ記入する。
3. 以後、同じファイルを自動で読み、実行時に有効なIDへ対応付ける。複数工程・部品を登録できる。現在の工程、確定済みの発話対象、把持で一意に絞れた候補だけを使う。照合できないときは収録を続け、位置案内を保留する。

既知の終端工程がある場合だけ、対応表の finishOnCompletion を true にする。その工程の開始と完了が観測された場合に終了する。未登録時は右グリップ＋Bを2秒、またはUnityのStopを使う。途中工程の完了は収録終了として扱わない。

## 保存と発表

- 観測は observations.jsonl、開始から終了までのマイク音声は session-audio.wav、文字起こし用に検出した発話は speech-audio、最終Tokenは scene-token.json、結果は experiment-results.html に保存する。ミュート解除やマイク再起動後は、連続録音を別のWAVに保存する。
- UnityのStop時も観測を閉じ、認識・結果生成は外部ランナーが継続する。終了後に届いた認識はWAVハッシュと収録・発話IDを照合し、派生した observations-final-replay.jsonl に追加する。未取込は結果に件数で出す。
- 実LLMの認証が必要なら実験管理の詳細設定のモデルURL／モデル名と起動環境の認証を使う。利用できないときはルールベース支援として記録する。独立注釈のない比較は正答率を出さない。

[対応表の形式例](fixtures/unity-observation-v1/scene-catalog.example.json) · [詳細設定と従来モード](experiment-dashboard.md)
