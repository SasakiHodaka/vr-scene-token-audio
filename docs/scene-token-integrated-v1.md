# 統合Scene Token v1候補

## 目的と位置付け

`scene-token-integrated/1` は、既存の観測・交換形式を廃止せず、4層の共通情報契約へ投影する形式である。既存の `scene-token-collaboration/1` はこれまでのUnity観測交換形式として保持する。既存ファイルやUnity DTOを一括置換せず、Python側で変換して段階的に統合する。

この版はアダプター出力とPC受信プロセスでのsidecar保存まで実装した候補である。Unity C#で直接読み書きする運用wire形式、Quest・別PC間の通信形式として確定したわけではない。

## 2026-12-17 v1実装契約の整理

この節は現行PC統合経路のフィールド意味を固定する。`scene-token-integrated/1` のwire schemaは当面追加フィールドなしで維持し、意味の変更や新情報項目が必要になった場合は同じ `/1` に無言で混ぜず、互換性を確認して版を分ける。

| 層 | v1で運ぶ情報 | 受信時の読み方 |
|---|---|---|
| `base` | 観測された現在状態、工程状態、カタログ、Checkpointの状態 | 現在状態の復元用。欠測を未取付・false・空状態へ変換しない。 |
| `history_summary` | 操作順序、順序範囲、操作回数、最新イベント、前イベント、Checkpoint tail | 順序は必ず `operation_order_scope` と組で解釈する。回数は対象イベント範囲が完全と確認できる場合だけ確定値にする。 |
| `situation_dependent` | 拒否/失敗、停滞、発話文脈、支援候補/結果、関係 | 根拠イベントIDと観測事実を保持する。対象・原因などの推定を観測事実に混ぜない。 |
| `on_demand_detail` | 詳細イベント、根拠本文、外部参照 | 未取得・取得失敗を明示する。要求範囲の完全性が確認できない詳細から全体回数や完全履歴を断定しない。 |

エンベロープの必須識別は `schema`, `identity`, `layers`, `transport`, `extensions`。`identity` はtoken/session/clock/座標系/連番/観測時刻/生成時刻/送信元schemaとsourceを識別する。`transport` はsnapshot・更新・差分・checkpointの区別、基底Token、更新番号、checkpoint識別子、観測欠落を示す。生成時刻は取得できないとき観測時刻から作らず `not_acquired` とする。

取得状態は `observed`, `not_acquired`, `not_applicable`, `unknown`, `retrieval_failed` の5つ。値を持てるのは `observed` だけ。これは情報の取得状態であり、解釈結果の `known / unknown / stale / ambiguous / unavailable` や `inferred` と混同しない。推定結果は解釈/支援出力側で根拠を付け、観測フィールドを上書きしない。

### 履歴・詳細取得の現在契約

- `frame_events` は当該観測frame内の順序、`session_spine` は同一sessionで取得済みの順序列、`checkpoint_tail` はCheckpointに同梱した範囲内の順序を表す。scopeが不明・未取得なら完全なsession履歴として答えない。
- 統合HTTP経路は256連番境界でCheckpointへ切り替え、Checkpointに最大256件のsource-event tailを付ける。この上限はCheckpoint tailの上限であり、全F2情報や送信側event archiveの保持上限ではない。
- 現行PC producerのF2 target-order spineはsession内の全操作から再構成しており、長期保持・rollupの上限はまだ実装契約として決めていない。10,000操作時のspine肥大化が確認されている。よって「履歴保持仕様確定」は未完了として扱い、増分化後に正確順序を保証する範囲、古い履歴の詳細取得先、取得不能時の棄権を明文化する。
- 詳細要求はsession/token version・sequence・対象filterを束縛し、応答を同じ要求へ相関させる。全体回数や完全順序を返すにはarchiveが対象session・sequence範囲・filterについて完全であることを証明できなければならない。部分archiveや期限切れ参照は `retrieval_failed` / `unavailable` とし、ゼロ件と取り違えない。
- 発話文脈summaryの `recent_rejections` は現在5秒窓、`held_parts` は把持/解放などの観測とgapで更新する。これは現行PC支援機能の窓であり、VR一般に妥当な鮮度閾値を確定したものではない。

したがって、**v1のフィールドと意味の固定は完了扱い、保持量・古い順序の回復・鮮度値の一般化は未完了**とする。既存JSON Schemaは各層のfield shapeと状態tagを検証するが、値の完全性やarchive coverageはruntimeの意味検証が担う。Quest/Unityや別端末wireとしての採用もEditor・実機検証まで保留する。

## 共通エンベロープ

```json
{
  "schema": "scene-token-integrated/1",
  "identity": {
    "token_id": "<source-schema/session/source-sequenceから生成したsha256>",
    "session_id": "...",
    "clock_id": {"status": "observed", "value": "..."},
    "coordinate_frame": {"status": "observed", "value": "..."},
    "sequence": 42,
    "observed_at_s": 12.5,
    "generated_at_utc": {"status": "not_acquired"},
    "source_schema": "pc-support/1",
    "source_id": "..."
  },
  "layers": {
    "base": {"state": {"status": "observed", "value": {}}, "processes": {"status": "not_acquired"}, "catalog": {"status": "not_acquired"}},
    "history_summary": {"operation_order": {"status": "not_acquired"}, "operation_order_scope": {"status": "not_acquired"}, "operation_counts": {"status": "not_acquired"}, "latest_event": {"status": "not_acquired"}},
    "situation_dependent": {"failures": {"status": "not_acquired"}, "stalls": {"status": "not_acquired"}, "speech": {"status": "not_acquired"}, "support": {"status": "not_acquired"}, "relations": {"status": "not_acquired"}},
    "on_demand_detail": {"events": {"status": "not_acquired"}, "evidence": {"status": "not_acquired"}, "references": {"status": "not_acquired"}}
  },
  "transport": {
    "mode": "snapshot",
    "source_version": {"status": "observed", "value": "..."},
    "update_sequence": {"status": "not_acquired"},
    "checkpoint_id": {"status": "not_acquired"},
    "checkpoint_sequence": {"status": "not_acquired"},
    "based_on_token_id": {"status": "not_acquired"},
    "observation_gap": {"status": "observed", "value": false}
  },
  "extensions": {}
}
```

各可変情報は `{status, value}` で表す。状態は `observed`, `not_acquired`, `not_applicable`, `unknown`, `retrieval_failed`。`observed` だけが `value` を持ち、それ以外は値を持たない。空配列は「取得済みで該当イベント0件」、`not_acquired` は「そもそも取得されていない」、`unknown` は「取得処理は行ったが値を確定できない」、`retrieval_failed` は「照会したが失敗/期限切れ」を表す。推定は観測フィールドへ上書きせず、状況層の別項目に根拠を添える。

## 4層の責務

| 層 | 含める情報 | 更新・送信の基本 | 古い/欠落データ |
|---|---|---|---|
| base | 部品状態・位置姿勢・取付、工程、座標系 | 状態観測時。初回snapshot/checkpointと変更差分 | 完全snapshotで置換。未観測はfalse/未取付に読み替えない |
| history_summary | F2操作順序、部品別回数、直近操作、checkpoint tail | 操作時に差分。summary/checkpointで同期 | 必ず `operation_order_scope` を付け、frame内・session spine・checkpoint tailを区別。保持窓より古い順序は詳細archiveへ照会、取得不能なら回答不能 |
| situation_dependent | 失敗・停滞・発話文脈・支援経過・関係 | 関連イベント時に追加/更新 | 期限切れ・根拠競合を不明/保留として扱う |
| on_demand_detail | 詳細イベント、根拠本文、過去中間状態、外部参照 | 受信側が必要時に要求 | 根拠や履歴の取得失敗を明示し、根拠なしの断定を避ける |

生成時刻はソース形式から取得できない場合 `not_acquired`。観測時刻と生成時刻を同じ値として埋めない。

## 既存形式からの変換

| 入力 | 変換 | 情報がない場合 |
|---|---|---|
| `scene-token-unity-observations/1` | 既存の `scene_token_collaboration.export_frame()` で検証済み区間に変換後、共通形式へ投影 | 元形式の欠測・根拠情報を保持 |
| `scene-token-collaboration/1` | メタ・状態・イベント・関係・参照を4層へ配置 | 既存メタのまま保持 |
| `pc-support/1` | 最新状態、F2 target order、speech_context/summaryを4層へ配置 | 全操作履歴や根拠本文は存在すると推測せず `not_acquired` |
| `scene-token-checkpoint/2` | 共通Tokenへ同一sessionのcheckpointを適用し、現在値、operation counts、順序tail、checkpoint ID/sequenceを記録 | セッション不一致、巻き戻し、不連続tailを拒否 |

CLI変換例:

```powershell
python -B Tools/scene_token_integrated.py pc-support input.json integrated.json
python -B Tools/scene_token_integrated.py collaboration input.json integrated.json
python -B Tools/scene_token_integrated.py unity packet.json integrated.json --frame-index 0
```

PC受信プロセスには任意の `--integrated-out` を追加した。これは既存Unity DTO出力 `--unity-out` と排他で、受信した `pc-support/1` を変換してatomicなJSON sidecarに書く。既存の入力wireやUnity DTOを変更しない。checkpoint適用関数はローカル試験済みだが、PCプロセス間の差分・checkpoint通信、Unity側の統合には未接続。

PC支援ループの通常経路もlocalhostの `/integrated-token` に統合snapshotを送る。HTTP受信routeは送信snapshotとの一致を検査したうえで、統合Tokenを永続子プロセスへ渡す。子プロセスは統合Tokenだけからビュー・事実・推定・ルール候補を作り、親はその事実を支援workerに使う。count質問で回数が未取得なら送信側の履歴を検索せず、情報不足を返す。親側はブラウザ表示用の旧形式も保持するが、子プロセスの判断入力ではない。

### 実行時に生成されたTokenの抜粋

次は同一PCの合成ワークベンチで、部品を把持し、誤った取付を試み、「これが入らない」と発話させた実行から取得した出力の抜粋である。IDはその実行時に生成された値。省略部分を含むため、完全なTokenではない。

```json
{
  "schema": "scene-token-integrated/1",
  "identity": {
    "session_id": "f0d2fe15b7304c05b18b117f450a7ffc",
    "sequence": 12,
    "observed_at_s": 3.0,
    "source_schema": "pc-support/1"
  },
  "layers": {
    "situation_dependent": {
      "failures": {
        "status": "observed",
        "value": [{
          "at_s": 2.25,
          "event_id": "f0d2fe15b7304c05b18b117f450a7ffc/9",
          "part": "magnetic-leg",
          "target_id": "board-slot"
        }]
      },
      "speech": {
        "status": "observed",
        "value": {
          "speech_context": {
            "held_parts": {
              "magnetic-leg": "f0d2fe15b7304c05b18b117f450a7ffc/7"
            },
            "latest_rejection": {
              "event_id": "f0d2fe15b7304c05b18b117f450a7ffc/9",
              "part": "magnetic-leg",
              "target_id": "board-slot"
            }
          },
          "speech": {
            "q9": [{
              "text": "これが入らない",
              "source": "persona_simulation"
            }, "f0d2fe15b7304c05b18b117f450a7ffc/12", 3.0]
          }
        }
      }
    },
    "on_demand_detail": {
      "events": {"status": "not_acquired"},
      "evidence": {"status": "not_acquired"}
    }
  },
  "transport": {
    "mode": "snapshot",
    "update_sequence": {"status": "observed", "value": 12},
    "observation_gap": {"status": "observed", "value": false}
  }
}
```

この出力では取付拒否が観測事実として保持され、発話文脈には把持対象と拒否イベントが含まれる。一方、発話対象が `magnetic-leg` だという推定ラベル自体はこのTokenに確定値として書き込まれていない。詳細イベント本体は `not_acquired` であり、根拠本文まで自己完結しているわけではない。

このTokenだけを別プロセスへ標準入力で渡した実行では、受信側は次の結果を返した。

```json
{
  "schema": "scene-token-integrated-receiver-result/1",
  "sequence": 12,
  "inferred_speech_target": {
    "status": "inferred",
    "value": {
      "part": "magnetic-leg",
      "basis": "current-observed-operation",
      "evidence_ids": ["f0d2fe15b7304c05b18b117f450a7ffc/7"]
    }
  },
  "fact": {
    "kind": "question",
    "part": "magnetic-leg",
    "target_basis": "current-observed-operation",
    "evidence": [
      "f0d2fe15b7304c05b18b117f450a7ffc/12",
      "f0d2fe15b7304c05b18b117f450a7ffc/7",
      "f0d2fe15b7304c05b18b117f450a7ffc/9"
    ],
    "input_basis": "integrated-token"
  },
  "support_candidate": {
    "status": "candidate",
    "text": "magnetic-legのboard-slotへの取付拒否が記録されています。向きと位置のどちらを確認しますか？",
    "specificity_level": 2,
    "evidence_ids": [
      "f0d2fe15b7304c05b18b117f450a7ffc/12",
      "f0d2fe15b7304c05b18b117f450a7ffc/7",
      "f0d2fe15b7304c05b18b117f450a7ffc/9"
    ]
  },
  "approval_required": true
}
```

これは `Tools/scene_token_integrated_receiver.py` のルールベース出力である。発話対象の推定は観測事実と分け、失敗原因を断定せず、支援候補を熟練者の承認待ちとして返す。受信プロセスは送信側の観測ログ・内部状態・正解ラベルを入力として受け取らない。

## F2・S5・checkpointの統合対応

- F2の `target_order` は `history_summary.operation_order` に保持する。根拠IDはその値に残し、根拠本文がない場合は詳細層を取得済みと誤表示しない。
- S5/F2のspeech contextとsummaryは `situation_dependent.speech` に入る。発話対象の推定は観測された把持・取付拒否イベントと区別する。
- checkpointで得たoperation countsとtailを `history_summary` に、checkpoint stateをbase層の補助フィールドに格納する。checkpoint sequenceは元PC Tokenのsequenceと別項目にし、単位の異なる連番を混同しない。
- 必要時詳細の要求・応答をtransport上で実施する通信プロトコルは今後の接続課題。

## 実装・検証範囲

実装は `Tools/scene_token_integrated.py`、JSON Schemaは `docs/fixtures/scene-token-integrated-v1.schema.json`。PC受信側で `--integrated-out` を指定してsidecarへ出す経路を追加した。テストはUnity観測→既存collaboration adapter→統合view、pc-support→統合view、状態タグ、checkpointのsession/sequence/tail検査を対象とする。

JSON Schemaは `jsonschema` 4.26.0のDraft 2020-12 validatorで検証した。任意の開発依存は `Tools/requirements-schema-validation.txt` に記録した。実ネットワーク、別PC、Unity C# DTO、Quest、実作業ログでの互換性は未検証。
