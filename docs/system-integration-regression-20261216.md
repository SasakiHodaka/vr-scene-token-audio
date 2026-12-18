# Scene Token 実運用統合の進捗（2026-12-16）

## 今回の変更

研究用投影と実運用受信器の共通基盤を拡張し、受信器が次を別々に返すようにした。

- `understanding`: 現在状態、操作履歴、工程、状況依存の問題、支援結果
- `derived`: 観測値と要求値から算出した位置・姿勢差、工程との不一致など
- `support_candidate`: 人が確認する支援候補、または `not_needed` / 情報不足
- `support_decision`: 支援候補、確認要求、支援不要などの判断

判断処理にケースIDや正解ラベルは渡さない。既存60ケースのラベルは評価側だけで読み、実運用受信器の出力と混同しない。

## PCプロセス間の構成

```text
PC作業側 (capture / pc-support/1)
  └─ 統合Scene Token snapshot（初回）
       └─ HTTP /integrated-token
            └─ 独立 receiver subprocess
                 ├─ Schema検証・共通解釈
                 ├─ 状態と問題を分離して復元
                 └─ 支援候補・必要時詳細要求を返す
  ├─ 後続更新: scene-token-integrated-delta/1
  ├─ 256連番の境界を越えた更新: checkpoint/2をHTTP送信
  └─ 詳細要求: HTTP /detail-request → 応答をTokenに適用 → receiverへ再送
       └─ 熟練者承認 → 初心者へのヒント → 支援結果ログ
```

差分は受信側が保持する基準Token IDと一致するときだけ適用する。連番が進まない差分、別セッション、誤った基準Tokenを拒否する。チェックポイントは同じ状態の回復再送を許すが、受信済み作業や支援判断を二重実行しない。

今回のPC支援ループではsnapshot、後続delta、明示checkpointをHTTP経由で確認した。256操作境界を実際に越える長時間試験、差分欠落からの自動再同期、二端末ネットワークはまだ検証していない。

## 共通解釈のコード抜粋

`Tools/scene_token_interpreter.py` の主な判定は次のとおり。

```python
history_status = (
    "observed"
    if history_layer["operation_order"]["status"] == "observed"
    or history_layer["operation_counts"]["status"] == "observed"
    else "not_acquired"
)
```

存在しない操作回数を0に置き換えない。詳細イベントの件数を全履歴の回数として回答するのは、応答の対象部品・イベント種別・連番範囲が要求と一致し、送信側がその範囲全体を保持している場合だけとした。部分履歴なら確認要求にとどめる。

```python
elif (detail.get("events") is not None and isinstance(detail_coverage, dict)
      and detail_coverage.get("complete") is True
      and detail_coverage.get("after_sequence") == 0
      and detail_coverage.get("through_sequence") == identity["sequence"]
      and isinstance(detail_query, dict)
      and detail_query.get("event_type") == "operation"
      and detail_query.get("part_id") == fact["part"]):
    fact["grabs"] = detail_grabs
    fact["detail_available"] = True
```

正常作業では支援候補を出さず `not_needed` とする。過去の失敗集計だけで現在の支援を繰り返さず、直近イベントや質問、位置・姿勢の観測差が支援を要するかを分ける。

## 既存60ケースを使った回帰

### 実運用受信器

各条件60ケース、合計300入力。候補数は正解率ではない。位置・姿勢の候補はH11〜H20、拒否イベントに基づく候補はH31〜H35だった。

| 条件 | 現在状態を観測 | 履歴を観測 | 検出した問題 | 候補 | 支援不要 | 処理エラー |
|---|---:|---:|---:|---:|---:|---:|
| B 基本情報 | 60/60 | 0/60 | 0/60 | 0/60 | 60/60 | 0 |
| C 基本＋履歴 | 60/60 | 60/60 | 10/60 | 5/60 | 55/60 | 0 |
| D 状況依存まで | 60/60 | 60/60 | 25/60 | 15/60 | 45/60 | 0 |
| E 詳細取得前 | 60/60 | 60/60 | 25/60 | 15/60 | 45/60 | 0 |
| F 全観測情報 | 60/60 | 60/60 | 25/60 | 15/60 | 45/60 | 0 |

Eは独立 receiver subprocess の直接入力回帰であり、PC親プロセスが行うHTTP詳細取得前の値である。したがって、Eの候補数は取得後の支援性能を示さない。正常作業で候補を出さないことを `not_needed` として明示した。

### 共有解釈器の評価投影

同じ60件の既存正解を、ケースに定義済みの質問へ投影したスコア。これは実運用受信器の支援精度ではない。

| 条件 | 回答可能な正解 | 情報不足による適切な棄権 | 根本的曖昧さによる棄権 | 誤った断定 |
|---|---:|---:|---:|---:|
| B | 10/10 | 45 | 5 | 0 |
| C | 25/25 | 30 | 5 | 0 |
| D | 50/50 | 5 | 5 | 0 |
| E | 55/55 | 0 | 5 | 0 |
| F | 55/55 | 0 | 5 | 0 |

60件全体で適切な回答または棄権だった件数は各条件60/60。合成データを用いた回帰で、未知作業への汎化や第三者評価ではない。

### 交換JSON量

回帰器が数えたTokenと必要時取得要求・応答のJSONバイト合計（localhost HTTPヘッダーを除く）。

| 条件 | 合計JSON量 | うち詳細交換 |
|---|---:|---:|
| B | 87,880 B | 0 B |
| C | 91,287 B | 0 B |
| D | 95,456 B | 0 B |
| E | 100,035 B | 4,579 B |
| F | 98,565 B | 0 B |

この既存データでは、EはFより1,470 B多い。必要時取得が総データ量を減らしたとは言えない。

## 実際の詳細取得・承認の出力

作者作成のPC合成イベント列で「脚を何回つかんだ？」を実行した。

詳細取得前:

```json
{"status":"needs_more_information","text":"対象部品の把持履歴を取得できません。熟練者に確認してください。","specificity_level":0}
```

取得後:

```json
{"status":"candidate","text":"magnetic-legの把持記録は1回です。","evidence_ids":["…/10","…/7"],"specificity_level":2,"claim_type":"observed_count"}
```

実行結果は要求461 B、応答553 B、JSON往復合計1,014 B、localhostクライアント計測10.97 ms、サーバー側フィルタ0.109 ms。応答には完全範囲と検索フィルターを示すcoverage情報を含めた。熟練者承認後のヒント「脚の把持記録は1回です。」が同じ根拠ID付きで保存された。これは単一の合成試行であり、通信性能一般や人の支援効果の測定ではない。

部分取得時は、応答に `complete:false`、取得開始連番、終了連番、イベント検索条件を付ける。1件返ったことを全期間の総数として回答しない回帰テストが通る。

## 差分・チェックポイント

`Tools/scene_token_integrated_delta.py` をPC送受信ループに接続した。

- 初回は統合Token snapshot。
- 後続は `scene-token-integrated-delta/1`。
- 256連番境界を越えた場合は `scene-token-checkpoint/2` を添付。
- Tokenの観測状態、履歴要約、状況層は同じ統合Schemaを維持する。
- 不明な操作回数はcheckpointでも `not_acquired` のままで、ゼロ件を捏造しない。

deltaの適用・基準ID不一致拒否とPC HTTP上のdelta/checkpoint受信はテスト済み。チェックポイント間隔の性能比較、欠落後の自動取得、切断再接続、履歴復元精度は未検証。

## 確認状況

- **実装・PCテスト済み:** 共通解釈の状態/問題/支援区分、詳細取得範囲の完全性、snapshot→delta、checkpoint受信、同じ状態の冪等回復。
- **今回の実行で確認:** 既存60件×5条件の受信器回帰300入力、共通投影回帰300入力、詳細取得から承認までの合成PC処理。
- **テスト:** `python -X utf8 -m unittest discover -s Tools/tests` → **496 tests passed**。
- **未検証:** 256操作境界を越える長時間の実データ、欠落/順序逆転時の自動再同期、Unity Editor実行、Unityリアルタイム3D、Quest、二端末通信、実音声、人を対象にした支援効果。

## 実行記録

- 受信器回帰: `docs/fixtures/integrated-scene-scenarios-holdout-v3/results/operational-receiver-regression-7.json`
- 共有解釈回帰: `docs/fixtures/integrated-scene-scenarios-holdout-v3/results/shared-interpreter-regression-7.json`
- 詳細取得の実行記録: `docs/fixtures/integrated-scene-scenarios-holdout-v3/results/detail-support-loop-count-demo-6.json`
- 12ファイルのSHA-256固定記録: `docs/fixtures/integrated-scene-scenarios-holdout-v3/results/runtime-regression-7-manifest.json`（検証成功）
- 本文・進捗・設計・引き継ぎの固定記録: `docs/fixtures/integrated-scene-scenarios-holdout-v3/results/system-integration-final-manifest.json`（下記を含めて凍結）
