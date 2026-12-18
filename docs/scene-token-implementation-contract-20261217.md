# Scene Token実装契約（2026-12-17）

これは現行のPC統合実装に対する仕様整理。研究上の最終最小構成を確定する評価結果ではない。

## 情報の出所と送信

|層 | 現行フィールド / 型 | 取得・更新条件 | 送信・保持 | 欠落時の扱い |
|---|---|---|---|---|
|基本情報 `layers.base` | `state` object（scene points/processes/time/gap, attachments, rotation）、`processes`、`catalog`。各値はtagged status | Unity観測とPC observation projectionで更新。作業定義は固定カタログ参照 | 現在状態はsnapshot/Deltaに含める。assembly定義本体は反復送信せず `assembly_definition_ref` で参照 | `not_acquired` / `unknown` / `retrieval_failed` を保持。Pose支援は必須部品poseがなければ保留 |
|履歴要約 `layers.history_summary` | 部品別operation order（範囲tag）、回数、latest event、previous event ID | 既知operationを増分処理。gap/unknownで完全性を失う | order tailは既定256件/部品。operation count・完全性はcheckpointで復元 | 欠落時に0件と断定せず`not_acquired`またはunknown。必要なら詳細取得 |
|状況依存 `layers.situation_dependent` | failures, stalls, speech, support, relations | 拒否、停滞、発話、承認などのイベント後に更新 | 関係する状態更新時にDelta。生音声は別経路 | 根拠不足・曖昧対象は保留。観測factとAI推定を混ぜない |
|必要時詳細 `layers.on_demand_detail` | events, evidence, evidence_refs, references | 問い/AI判断に必要な範囲が要約だけで足りない場合 | Detail requestで範囲指定して取得。長期archiveから回答 | 取得失敗は`retrieval_failed`として伝播し、不在を空集合にしない |

`scene-token-integrated/1` のtag statusは `observed`, `not_acquired`, `not_applicable`, `unknown`, `retrieval_failed`。Deltaは直前token ID/sequenceを基準にし、欠落または不一致時はCheckpoint/full resyncを使う。F2のorder tail既定値256は設定可能。

## 作業定義と空間補正

作業定義はSessionの `assembly-definition.json` から一度読み、Scene Token本体とは別の固定カタログとして識別する。必要な参照は `definition_id` と `version`。Sessionはこの参照をintegrated tokenのextensionsへ載せる。Token側refが不一致なら補正値を出さない。

動的な部品poseはToken observationの位置・Quaternion・座標系・時刻・event IDを使う。位置と姿勢の観測差は100 ms以下、最新観測から500 ms以下を要求する。固定socketなら作業定義のposeを使う。動くsocketには`observed_name`を指定し、socket位置・姿勢・時刻・event IDも照合する。姿勢補正の根拠IDにはpart位置/姿勢、動的socketの位置/姿勢（使用時）、`assembly-definition:{definition_id}@{version}`を含める。

計算結果は数値事実として `pose_correction` に保持する。AIは計算済みの値を説明に使えるが、Quaternionや移動量を推測しない。forecastはobserved attachment状態とDAGから生成し、専門家の参考情報であって初心者への自動指示ではない。

## 確定状況

- 現行PC field mapping、pose evidence、鮮度、definition refの識別契約を記録。
- Unity C# DTOへpose correctionとdefinition referenceを追加。Unityの実行コンパイル/JSON round tripは未確認。
- 4層の意味は現行実装を記述したもの。全項目の用途別保持期限、一般VR最小項目、実機上の単位/座標校正は未確定。
- 動的socketのadapterはPCテスト済み。実Unityからsocket観測を送る経路は未検証。

## 工程DAGをScene Tokenへ結び付ける契約

`assembly-definition.json` はSession開始時に検証し、Session内では同じ `AssemblyDefinition` を操作受付、Attachment状態投影、expert forecast、支援候補、Unity向け支援配送、復元に渡す。固定作業定義はTokenごとに再送せず、Tokenの `assembly_definition_ref` および支援配送の同refでID/versionを識別する。保存済み定義のversionと異なる定義を指定した再開は拒否する。

|工程項目|定義データ|Token/状態への反映|不一致・欠落時|
|---|---|---|---|
|工程識別|`phase`|`scene.processes` と進捗DAG|未知phaseは定義不一致として使用しない|
|必要部品|`part`|把持・attachment・操作履歴|観測対象が曖昧なら支援対象を保留|
|取付先|`mount` / `alternatives`|観測attachmentのtarget ID|定義外targetは誤取付候補。数値補正は行わない|
|先行条件|`prerequisites`|attachmentから完了phaseを導出し、ready/blockedを計算|先行工程未完了なら開始・予測対象として保留|
|反復条件|`repeatable`|完了後も再実行可能なready phase|物理的な取り外し結果が観測されない限り未完了へ戻さない|
|姿勢条件|部品/socket local frame、対称姿勢、許容誤差|pose solverとUnity deliveryの数値案内|ID/version/frame/鮮度/根拠のいずれか不一致ならhold|

PC trialのoperation eventを再生して部品保持・attachmentを復元し、同じ定義に照合して完了phaseを復元する。取り外し時は定義上の後続依存工程を逆順で解除し、再試行可能にする。並行工程は依存条件が満たされる限り任意順序で完了可能。これはシミュレーター上の状態機械であり、物理工程の安全性や実機操作を証明するものではない。

現在の開発用fixture `panel-kit@dev-1` はbase rail完了後にleft/right panelが並行可能となり、両panel完了後にcross braceを許可する。観測にsocket poseがないテストでは作業定義refと対象IDだけを支援へ渡し、空間数値はholdする。

## 2026-12-17: DAG observation semantics and receiver bridge

The earlier cascade detach was removed. Only the selected part gets a detach observation; downstream attachments remain observed while prerequisite-dependent phase validity is marked invalidated. Archive restore preserves this distinction. Reattaching prerequisites revalidates extant physical attachments without inventing operations.

The PC source now computes assembly_progress; the integrated token carries observed process states and derived DAG state separately in the base layer. Expert display and Unity JSON map the same versioned definition reference and progress. A receiver-only test confirms the DAG fields are recoverable from scene-token-integrated/1 without reading pc-support history. Multiple recent rejection observations are retained; the current event is primary for expert review.

See docs/scene-token-assembly-state-semantics-20261217.md and docs/assembly-dag-workflow-integration-20261217.md. Unity Editor/Quest are unavailable; C# DTO is statically updated but not compiled/run in Unity. Latest full-suite status is being refreshed.
