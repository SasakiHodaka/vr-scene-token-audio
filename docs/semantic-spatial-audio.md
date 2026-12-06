# Scene Tokenを用いた意味的空間音声

この文書は既存の意味的空間音声機能を説明する。遮蔽の検出・緩和は現行のScene Token構成研究と主要評価の対象外。既存機能・試験は互換性のため保存する。

2026-11-17。最新ユーザー指示により、Scene Token構成の研究に意味的空間音声の応用層を追加した。既存AVSP/contextの形式・入力・比較結果は変更しない。

後続更新：[Python Tokenからの接続](scene-token-audio-bridge.md)を実装した。context/1を内包する音声拡張TokenをPythonで生成・復元し、Unityへ派生ビューを渡すファイル再生。以下の「Python未接続」は初期追加時の記録である。直接C# contextデコード・実通信・人への効果は引き続き未実装/未検証。

## 目的と定義

本システムでの意味的空間音声は、発話と工程・聞き手との明示的な関係を使い、話者の空間的位置を保ちながら、関連する聞き手への音声の明瞭さを調整する方式である。距離だけでは表せない作業上の関連性を、空間音響の提示制御へ反映する。

例えばAがモーター取付完了を通知したとき、離れた場所で後続の配線を担当するBにも関連する。現在の工程依存ルールでBを選び、B側のAの音声について遮蔽減衰とローパスを緩和する。近くにいるだけの非選択者には通常の空間音声を保つ。この工程モデルは仮モデルであり、真の関連性の正解を保証しない。

## 文献上の位置付け

- Xie et al., Deep Learning Enabled Semantic Communication Systems, IEEE TSP, 2021, [原論文](https://arxiv.org/abs/2006.10685)。要旨を確認。文章の意味復元を目的とする学習型通信の考え方を参照する。今回の実装はTransformer・学習型符号化器・物理通信路を再現していない。
- Weng et al., Deep Learning Enabled Semantic Communications with Speech Recognition and Synthesis, [原論文](https://arxiv.org/abs/2205.04603)。要旨を確認。認識関連特徴の伝送と話者情報を利用した音声再構成を扱う。本実装はASR/TTSや意味圧縮を導入しておらず、原音声を維持したアプリケーション層の文脈依存制御である。
- Yan et al., ConeSpeech, IEEE TVCG / VR, 2023, [著者の研究紹介・要旨](https://rochester-bear-lab.github.io/publications/2023-conespeech.html)。視線方向の円錐領域で発話の聞き手を選ぶ手法。今回の工程関係による選択と対比する。本文全体の精読や再現実験は未実施。

以上を踏まえた本研究の設計判断であり、文献が本方式の有効性を実証したとは扱わない。「Semantic Communication inspiredな作業文脈に基づく音声提示制御」と説明できるが、DeepSC型の意味通信器実装済み・帯域削減済みとは説明しない。

## システム構成

```text
原音声（録音/将来の音声通信） ───────────→ 話者別3D AudioSource
                                                    ↑
位置・遮蔽 → SceneStateCollector ─→ SemanticSpatialPolicy → Renderer
                                           ↑
発話/工程/状態変化のラベル → DependencySceneToken
工程状態・担当・依存グラフ → RecipientSelector(Proposed)
                                ↓
SemanticAudioContext（対象聞き手・関連性・根拠・有効期限）
```

音声と意味メタデータを別経路で扱い、speakerId/utteranceIdで対応する。実装はローカル、1話者×1聞き手の音声経路に1つのSemanticSpatialAudioを置く。現APIは同じ話者の最新発話1件を保持する。発話終了または期限切れで意味による緩和を解除する。

Scene Tokenの役割は、発話・工程・空間観測の対応を運ぶ根拠付きインターフェースである。今回のUnityアダプタは既存DependencySceneTokenから動作する。Pythonのscene-token-context/1 wire decoderとの接続は未実装で、contextから自動的に音が変わると説明しない。

## 実装と接続

- SemanticSpatialPolicy：純粋な判定関数。音響パラメータと判定理由を返す。
- SemanticSpatialAudio：現在の空間観測を毎フレーム取得し、判定結果を既存SpatialAudioRendererAdapterへ適用する。
- SemanticAudioContext：発話/話者/聞き手/工程/根拠ID、関連性、観測時刻、有効期限。時刻はUnityのローカル単調時計。端末間同期は未対応。
- Scene Token Audio > Create Semantic Spatial Audio Preview：専用シーンを作成。InspectorのspeechClipに利用許可のある発話録音を割り当ててPlayし、3方式と手動完了通知を切り替える。録音未指定でも判定・音響パラメータは確認できる。合成発話やマイク録音は自動生成しない。

既存モデルへ工程状態を反映した後にSubmitを呼ぶ。Submit自体は工程状態を変更しない。工程状態・担当変更で関連性が変わる場合は呼出側が根拠付きで再Submitする。現アダプタは変更を自動購読しない。EndUtteranceは対応する発話IDだけを解除する。

同じAudioSource/RendererをSceneTokenAudioManagerやDependencyAudioExperimentと共用しない。既存のvolume制御との同時使用は対象外。3D音源であることとCollector/Rendererの音源一致を実行時に確認する。

## 音響条件と比較

|条件|意味の利用|提示|
|---|---|---|
|SpatialOnly|なし|通常の遮蔽減衰・ローパス|
|UniformClarity|なし|全ての発話で一律に遮蔽を緩和|
|SemanticClarity|根拠付きかつ有効な聞き手別関連性|選択された発話だけ遮蔽を緩和|

初期ルールは遮蔽量oに対し残存遮蔽r=o×(1-relief)、gain=1-0.8r、cutoff=22000-20000r Hz。reliefは通常0、緩和時0.75。完全遮蔽なら通常gain0.2/2000Hz、緩和gain0.8/17000Hz。既存音量に乗算し、平滑化して適用する。係数は実装上の初期値で、知覚最適化済みではない。

話者位置・方向・spatialBlend=1・AudioSourceの距離減衰を維持する。距離減衰の補償やHRTF追加は今回しないため、非常に遠い声が確実に聞こえる保証はない。物理遮蔽と異なる提示になるため、明瞭さと空間的自然さの両方を評価する。遮蔽なしでは本方式と通常方式の差がなく、全場面で利得がある設計ではない。

根拠欠落・未来・期限切れ・経路不一致では通常提示へ戻す。非選択音声を消音しない。根拠IDは追跡可能性のためであり、ラベルの真偽を検証する認証ではない。未観測の対象・主体を推定しない。警告/要求に状態変化がなければ既存Proposedは選択しないので、緊急通報の代替にはしない。

## この層を入れる意味と評価

説明の中心は「Scene Tokenに保持した意味的関係を、聞き手別の提示判断へ接続することで、その情報が通信目的に役立つか検証できる」である。単に情報を保存できるだけでなく、何を保持しないと誤選択・聞き逃しが生じるかを測る応用先となる。

主仮説：同じ発話・位置・音量条件で、SemanticClarityはSpatialOnlyより関連発話の理解を改善し、UniformClarityより無関係発話による妨害を抑えられる。独立した工程担当者による関連性正解を用意し、関連発話の内容理解、応答時間、誤操作、無関係発話への反応、話者方向同定、自然さ/負担を比較する。ラベル付与ルール自身を正解にしない。

Scene Tokenの必要性は、①音響のみ、②工程ラベルを直接渡す方式、③同情報の索引付きログ、④Tokenを渡す方式で比較する。同じ情報なら提示が同じになる可能性があり、それ自体はToken固有の利点ではない。Token側では根拠保持・欠落/期限判定・情報取得費用を評価し、対象/担当/根拠/時間情報の除去で変化する結果を調べる。音響制御の効果をToken形式の優位性と混同しない。

現時点はローカル最小実装。ASR・意味理解モデル・音声圧縮・Photon・実通信・Quest聴取・参加者実験・帯域削減・人への効果は未実証。最新context比較で索引付きログへの優位性がなかった結果は維持する。

## 検証記録

2026-11-17、Tools/Run-UnityTests.ps1でEditMode69/69・PlayMode12/12成功。Logs/editmode-results.xml、Logs/playmode-results.xmlのPassedを確認。新規6件のEditModeと1件のPlayModeで、聞き手の相違、未来/期限切れ、根拠欠落、比較条件、工程から音響への接続、発話終了時の通常提示、無効化時の元音量復帰、位置/距離減衰の維持を確認した。人が発話を聞き取れたという検証ではない。

