# Scene Token仕様：音声・空間・操作・工程

2026-11-16。研究題目：**VR遠隔協調作業(意味的空間音声・通信手法)のためのScene Tokenの構成**。構成・情報保持・復元の妥当性を研究中心とし、支援調整・受信者選択は応用とする。

本書のv1/v1.1は動作する既存仕様として維持する。[再設計案](scene-token-context-design.md)から状態＋区間イベント＋限定関係を別版scene-token-context/1に最小実装した。[新構造の結果・未実装範囲](scene-token-context-results.md)を参照。旧AVSPと新contextの結果を混ぜない。

## 既存構造

Assets/Scripts/SceneTokenAudio/Core/SceneToken.csの8項目は以下のとおり。

|項目|C#型・単位|定義・更新元|
|---|---|---|
|timestamp|double、秒|Time.realtimeSinceStartupAsDouble、収集時刻。発話開始時刻ではない|
|sourceId|string|設定された音源ID。話者本人との対応は未保証|
|distance|float、m|音源とlistenerのワールド座標差の長さ|
|relativeDirection|TokenDirection(float x,y,z)|listenerローカル座標の単位方向。同位置ならゼロ|
|occlusion|float|Detector値0〜1、未取得は-1|
|taskPhase|TaskPhase enum|Unknown/Preparation/Assembly/Verification/Emergency。設定値であり工程ID・進捗ではない|
|priority|float、0〜1|TaskStateControllerの設定値|
|timeToDeadline|float、秒|TaskStateControllerから取得した残り時間。なしは-1|

SceneStateCollector.TryCollect→SceneTokenGenerator.Generate→SceneTokenSerializerが生成・JSON往復経路。Managerは初期20 Hzで収集し、取り逃したtickは遡及生成しない。Generate単体は検証せずSerializerが検証する。sourcePosition/listenerPositionはSceneStateにはあるがTokenにはない。録音波形・ASR・発話状態・発話/操作イベント・工程ごとの状態はこの8項目にはない。

DependencySceneTokenはutteranceId/speakerId/targetProcessId(string)、intent(SpeechIntent)、hasStateChange(bool)、before/after(ProcessState)、priority(float)、spatialObservation(SceneToken)を保持する別構造。明示的にラベル付けされた発話・工程変化であり自動検出ではない。WorkProcessはid/assignee/state/prerequisitesを保持。操作イベントはこれらにもなく、既存コードだけでは今回のC2は評価できない。

研究正本../scene-token-papersには9項目イベント射影、indexed_events/explicit_relations比較器、対話中心生成・復元器、模擬組立器、Unity PC自動組立ログが既にある。旧dialogue-centred-v1のC1対話/C2対話＋工程/C3対話＋工程＋動作・対象物は今回と異なる。旧コード・結果を保持し、今回の条件は独立した版名で識別する。既存実収録再生器は改修せず再利用した。

## オフライン仕様 scene-token-avsp/1

評価用の最小イベント仕様v1を固定する。Unity既存DTOの置換や移植完了ではない。実装はTools/offline_scene_token.py。条件はC1音声＋空間、C2操作追加、C3工程追加。

1ファイルで1セッション・1時計・1固定音源/listenerペアを扱う。実ID対応は収録台帳に保存する。v1にペアID・listener姿勢はなく、多ペア混在、方向のワールド再変換は対象外。

|共通項目|JSON型|定義・制約|
|---|---|---|
|schema|string|scene-token-avsp/1|
|provenance|string|synthetic/measured/unity_pc_automation。取得方法の宣言であり自動認証ではない|
|session_id / clock_id|string|空でないセッション・時計ID。別時計を直接混ぜない|
|coordinate_frame|string|unity_world_m_listener_local_direction固定|
|events|array|順序付きイベント列。空配列も検査可能|
|event_id|string|セッション内一意|
|sequence|integer > 0|観測受付順、単調増加。欠測・条件除外による欠番は許す|
|occurred_at_s|非負数 または null|取得できた発生時刻、同時計のみ。取得不能ならnull|
|observed_at_s|非負数|受付時刻、単調非減少。発生時刻以上|
|domain|string|audio/spatial/operation/process|
|facts|object|観測パッチ。省略は更新なし、nullは不明への更新|

有限数のみ、boolを数値として受理しない。JSON重複キー、NaN/Infinity、不明項目、重複ID、逆行sequence/観測時刻は拒否する。発生→観測の差は同時計が保証された範囲だけで解釈する。端末間時計補正・受信時刻は未実装。復元は観測順のas-of状態で、発生順へ並べ替えない。

|領域・項目|JSON型|定義・更新条件|
|---|---|---|
|audio.speaker_id / utterance_id|string、毎回必須|通知に基づく話者・発話ID。v1のIDに`/`は禁止|
|audio.speaking|bool/null|発話開始・終了・snapshotで明示更新。音源の存在からtrueにしない|
|audio.event|string/null|start/end/snapshot。本文・波形は対象外|
|spatial.source_position_m / listener_position_m|3数値配列/null|Unityワールド座標[m]、左手系、Y上、Z前。サンプル時更新|
|spatial.distance_m|非負数/null|固定ペアの距離[m]|
|spatial.direction_listener|3数値配列/null|listenerローカル単位方向。同位置で方向未定義なら[0,0,0]|
|spatial.occlusion|数0〜1/null|Detector値。方式/LayerMaskは収録台帳へ。未測定はnull|
|operation.object_id|string、毎回必須|安定した部品ID|
|operation.actor_id / target_id|string/null|通知を根拠とする主体・対象相手。不明はnull|
|operation.event|string/null|grab/release/move/attach/detach/snapshot。コールバック等で更新|
|operation.position_m|3数値配列/null|部品のワールド位置。moveの周期・閾値は取得側で固定|
|process.process_id|string、毎回必須|安定した工程ID|
|process.state|string/null|not_started/started/completed/blocked。工程管理の明示通知で更新|
|process.progress|数0〜1/null|工程管理から取得する割合。取付数から暗黙計算しない|
|process.evidence_id|string/null|通知・評価根拠の外部参照。模擬ではシナリオステップ|

復元キーは音声speaker_id/utterance_id、空間pair、操作object_id、工程process_id。各項目の最後の観測を保持する。operation.eventは最後の通知であり現在把持中フラグではない。target_idは最後に通知された対象であり現在の接続グラフの保証ではない。detach等で不明化するならnullを明示する。v1は物理関係の推論をしない。

工程開始・遷移・完了は外部工程管理の判定を観測として保存する。発話「終わりました」、attach、progress=1だけからcompletedを生成しない。模擬工程通知は手書きシナリオの仮定であり実工程の判定妥当性を証明しない。validatorは型・範囲・順序の検査までで、物理整合性や開始/終了の整合性は取得側で検証する。

## 未確定事項と実接続準備

### 互換拡張 scene-token-avsp/1.1

失敗・中断シナリオに必要な明示観測として、operation.eventにgrab_failed、process.stateにpausedを追加した。v1を黙って広げずschemaが1.1の場合だけ許可する。新フィールド・暗黙推定は追加しない。grabは確認された成功、grab_failedは試行失敗通知であり、失敗を把持成功へ数えない。paused→startedは工程管理が通知した再開であり、自動的に習熟度や成功へ結び付けない。v1の旧fixture・出力は維持する。仕様と評価上の限界は[妥当性検証](avsp-validation-protocol.md)を参照。

固定したのは型・単位・更新/欠測規則とオフライン評価手順。実話者/音源対応、実工程一覧とSDK状態対応、完了の独立判定基準、移動収録周期、遮蔽方式、時計対応は未確定。旧8工程を実組立へ流用せず、SDKの3活動（Parts Quiz/Drone Assembly/Drone Control）を組立3段階と扱わない。

接続候補：発話start/end、grab/release/attach/detach、位置サンプル、工程状態/進捗変更、初期snapshot。確認順は①ID/時計/座標台帳、②既存通知を無変更で取得、③元イベントとTokenのID・件数照合、④実状態との独立照合、⑤Quest性能・欠落確認。主体不明、取付両側通知、再通知を保持し、初期snapshotを実操作に数えない。今回は実操作Unity・SDK・シーン・遅延修正モジュールを変更していない。
