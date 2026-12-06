# Cycle 1 — 現行システムと学習支援の設計

支援と構成比較の実行結果、および遠隔構成の更新は[改善サイクル2](support-context-results.md)を参照。

12月12日までの優先順位とC1〜C5の比較条件は[研究計画](dec12-research-roadmap.md)にまとめた。

2026-11-20。ドローン組立のモーター取付を例にする。初心者は部品と前提工程を確認し、迷った点を熟練者に質問する。熟練者は作業文脈を参照して、初心者が次の操作を自分で選べるよう支援する。以下の現行構成はローカル作業ツリーを基準にした。

| 要求 | 機能・モジュール | 確認状況 |
|---|---|---|
| 操作・位置・工程を記録し、取付と工程完了を区別する | [Unity観測アダプター](unity-observation-integration.md) | 保存済み自動取得ログで再実行 |
| 発話対象・担当・前提工程を根拠付きで共有する | Token生成・受信復元、Pythonの[観測パイプライン](../Tools/unity_observation_pipeline.py) | ローカルファイルで復元。遠隔配送は設計段階 |
| 文脈が不足する場合に確認・保留できる | 復元ステータス、[助言適用チェック](../Tools/scene_token_advice_check.py) | ローカル判定 |
| 初心者と熟練者が質問・理由・フィードバックを交わす | 双方向通話、加工対象の指定、緊急優先中継 | 設計段階 |
| 支援を段階化して、試行ごとのつまずきと自立を追う | [履歴型支援と記録](support-learning.md)、[評価票](cycle-evaluation-template.md) | 固定・履歴適応の別系統をローカル実装。対話接続と人の成長評価は今後 |

## 1. 現行構成図

```mermaid
flowchart LR
    U["Unity 組立・明示観測マーカー"] --> A["観測アダプター"]
    A -->|観測 JSONL| P["Python 正規化・区間化"]
    P -->|Scene Token JSON| T["ローカルファイル"]
    T -->|F / W / R の配送条件| R["受信側復元"]
    R -->|復元値と根拠 ID| V["PC ローカルプレビュー"]
    R -->|工程・前提・根拠| D["助言の適用／停止／保留チェック"]
    R -->|派生 replay JSON| S["Unity 音声リプレイ"]
    C["別系統のローカル支援コントローラー"] -->|試行 JSONL| J["固定・履歴適応の比較器"]
```

Unity側の発話マーカーは明示観測。原音声の端末間配送は図3の設計に含む。音声提示には受信側で復元した派生ビューを使う。 [プレビュー](../Tools/scene_token_pc_preview.py) ・ [Unity音声連携](unity-observation-integration.md)

## 2. Scene Tokenの定義とアクティビティ図

Scene Tokenは、ある時点までに観測した作業文脈を受信側で復元するための構造化データ。今回の形式は UTF-8 JSON の `scene-token-unity-observations/1`。封筒の `metadata` にセッション・時計・作業カタログ、`tokens[]` に各区間を置く。フィールドの対応は次のとおり。

| 分類 | 現行フィールドと役割 |
|---|---|
| メタ情報 | `schema`、`metadata`、区間の `index` と `at_s`。観測受付時刻を1秒境界へ割り当てる |
| 状態 | `snapshot.state_end`、`snapshot.process_states`。部品位置、発話中かどうか、工程の到達状態 |
| イベント | `tokens[].events`。操作・発話開始終了・関係更新等の観測列。連番と時刻を持つ |
| 関係 | `snapshot.relations`。発話対象、担当、前提工程の更新・撤回。受信側が関係をたどって関連性を導出する |
| 根拠 | `evidence_id` と `snapshot.evidence`。状態や関係から元観測へ戻る |

[実際のJSON Schema](fixtures/unity-observation-v1/scene-token-unity-observations.schema.json) ・ [観測・受信手順](unity-observation-integration.md)

当面の設計仮説は、表現の骨格を共通にし、作業差はカタログとイベント種別、時間差は観測時刻・区間境界・鮮度、習熟度差は外部の試行履歴と支援方針で扱う構成。初心者と熟練者の役割・担当は関係として観測できる。習熟度や支援履歴の追加が必要かは、同じ作業文脈を与えた場合に支援選択でどの情報が効くかを比較して決める。

```mermaid
flowchart TD
    A([保存ログを読み込む]) --> B["観測形式・連番・時刻を検証"]
    B --> C["区間のイベントを適用し状態・関係・根拠を更新"]
    C --> D["Token JSON を保存"]
    D --> E{"受信条件"}
    E -->|F 全履歴| H["指定時点までの全区間"]
    E -->|W 区間単独| I["指定区間のみ"]
    E -->|R 欠落復旧| J["中間区間を欠いた履歴"]
    H --> K["指定時点の状態・関係・履歴を照会"]
    I --> K
    J --> K
    K --> L{"値と履歴範囲を確認できるか"}
    L -->|確認できる| M["値と根拠 ID を返す"]
    L -->|対象が不明または必要履歴が不足| N["unknown または unavailable を返す"]
    M --> O["期待値と照合し正答・誤断定・欠測を保存"]
    N --> O
```

## 3. 初心者・熟練者・AIのやりとり（遠隔設計案）

```mermaid
sequenceDiagram
    participant N as 初心者 VR
    participant E as 熟練者 PC
    participant T as Token受信・復元
    participant A as AI支援
    N->>T: 操作・部品位置・工程・明示マーカー
    T-->>E: 作業状態と根拠
    alt 緊急指示
        E->>N: 緊急指定の原音声を優先中継
    else 通常の会話
        N->>E: 「ここに付けてよいですか」
        E->>N: 「どの部品を見ていますか」
        opt 熟練者が助言を加工用に指定
            E->>A: 指定音声と対象を別経路へ送る
            A->>T: 発話対象・前提工程・根拠を照会
            alt 根拠が十分
                A-->>N: 「取付前に確認する工程は何ですか」
            else 対象が曖昧または根拠不足
                A-->>E: 確認依頼または提示保留
            end
        end
        N->>E: 推測・理由・自分で選んだ次の操作を説明
    end
```

通常通話は支援処理と並行して継続する。加工用に指定した発話は専用経路で扱う。初回の実演から、段階的に具体ヒント、問い返し、見守りへ移る方式を比較する。判断材料は試行番号に加え、観測されたつまずきと自力での検証。既存の履歴型支援の上に検証する仮説として扱う。

## Cycle 1 の再実行

保存済みUnity自動取得ログ23観測から6 Tokenを生成し、元観測の往復一致を確認した。作者設定の15問と、発話文脈の追加試験入力12問を使った。Pythonテストは155件合格。

| 受信条件 | 正答 | 取得不能 | 誤断定 |
|---|---:|---:|---:|
| F 全履歴 | 15/15 | 0 | 0 |
| W 区間単独 | 12/15 | 3 | 0 |
| R 中間欠落 | 6/8 | 2 | 0 |

Rは初期7問を適用外とした。取得不能はWで操作回数・履歴、Rで操作履歴と取付回数。現在状態のsnapshotから全期間の操作履歴を保証できないため保留する。発話文脈の比較では生ログ・Token・索引付きログが各12/12（根拠追跡各10/12）、状態のみは5/12（根拠追跡0/12）。

```powershell
$cycle = 'SceneTokenLogs/review-20261120-v1'
$sourceLog = 'SceneTokenLogs/unity-observation-automation-v1-final/source-observations.jsonl'
$fixtures = 'docs/fixtures/unity-observation-v1'
New-Item -ItemType Directory -Path $cycle -Force | Out-Null
python -B Tools/unity_observation_pipeline.py $sourceLog "$cycle/capture" --config "$fixtures/automation-config.json" --queries "$fixtures/automation-queries.json"
python -B Tools/run_speech_context_comparison.py $sourceLog "$fixtures/automation-config.json" "$fixtures/speech-context-scenarios.json" "$cycle/speech.csv"
python -B -m unittest discover -s Tools/tests
```

保存先は `capture/report.json` と `speech.csv`。今回の動作確認は既存ログのオフライン再生。新規Unity収録、遠隔通話、実際の初心者の成長、生成AIによる判定は未評価。

次サイクルでは、操作履歴が欠けるW/Rと対象不明のケースを [評価票](cycle-evaluation-template.md) に固定し、明示対象・工程完了マーカーを含む新規記録で独立注釈と突き合わせる。Tokenの復元が妥当な場面から支援方針の比較へ進める。各サイクルで差分、再試験、図の更新箇所を同じ評価票に残す。
