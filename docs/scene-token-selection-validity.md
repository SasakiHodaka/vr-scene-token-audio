# 構成選択の公平性と評価データの検証

従来のC1〜C6は[統合比較](scene-token-selection.md)に保存した。今回の比較では、方式選択による効果と、選んだ情報をどうエンコードするかによる効果を切り分けた。

## 同じ情報範囲での比較

16問（保存Unity自動取得11問、合成5問）の照会・観測カットオフ・時間・根拠要件・参照取得可否を共通にした。C6で使用した選択規則を全方式に提供し、抽出後に同じ時計・区間・連番、意味値、根拠、参照を渡した。受信した内容は方式ごとに共通形式へ戻し、全項目が一致することを実行中に検査した。選択器の入力には期待値や将来観測を含めない。

| 方式 | 表現 | 文脈／支援／根拠 | 初回JSON | 追加取得 | 合計 | 受信処理中央値 |
|---|---|---:|---:|---:|---:|---:|
| C6 条件選択 | 選んだ情報のJSON | 10/10・4/4・2/2 | 6,427 B | 2,835 B | 9,262 B | 18.20 µs |
| C7 抽出生ログ | 抽出レコードのJSONL | 10/10・4/4・2/2 | 6,477 B | 2,835 B | 9,312 B | 22.90 µs |
| C8 抽出索引付きログ | 項目キーによる索引付きJSON | 10/10・4/4・2/2 | 6,427 B | 2,835 B | 9,262 B | 16.45 µs |
| C9 抽出v1型 | v1から取り出した同じ値を5分類に配置 | 10/10・4/4・2/2 | 7,654 B | 2,835 B | 10,489 B | 20.45 µs |

C9は抽出結果にv1の分類を適用した実験用投影であり、全履歴を持つ既存C3や、Schema適合が必要な運用v1のパケットとは別。C6の従来値7,118 Bと今回の9,262 Bの差は、全方式に共通の照合メタ情報を付けたため。各方式で誤断定0/16、期待した保留1/1、判断のモデル時点の合計4。保存ログに全文がない1問は、保留が期待値。

受信処理は各問9反復の中央値を求め、さらに16問で集約した。共通の情報抽出は中央値67.1 µs。C8の索引作成は中央値0.55 µs、保持サイズは16問の索引の直列化サイズ合計6,427 Bで、ペイロードを含む。索引作成のCPU時間と保存表現の大きさを分け、後者は常駐メモリの測定値として使わない。少量JSONを処理したローカル測定なので、受信時間の小差から実運用の速度差は判断しない。 [同条件の結果CSV](../SceneTokenLogs/research-framework-review/selection-matched.csv)

**意味情報と選択条件が同じなら、C8はC6と同じ答え・サイズを得た。** 先行比較で見えた大きなバイト差には、送る情報範囲の違いが含まれる。時刻・根拠・状態を照合できる契約と、用途や期限に応じてその情報を選ぶ手順を研究成果として扱う。索引付きログにも同じ手順を適用できるため、形式固有の優位や新規性は未確立。

## 用途・期限・観測が変わる場合

参照の遅延・不達と途中参加は既存16問を再利用した。追加した5本の合成時系列で、未知の用途、用途切替、複数用途、期限の短縮、待機中の観測更新を比較した。

| 条件 | 適用した判定 |
|---|---|
| 用途が不明 | 用途が宣言されるまで用途依存の判断を保留 |
| 用途が変化 | 旧用途の結果を現在の回答として採用しない |
| 複数の用途 | 照会ごとに回答を管理。要約の判断と詳細確認を独立して進める |
| 期限が短縮 | 新しい期限で残り時間を計算し、取得見積もりが間に合わなければ同梱を選ぶ |
| 作業状態が更新 | 照会と観測の版を結び、古い応答が遅れて届いたときに拒否 |

版照合を外した条件では、完了が到着した後に古い「開始済み」の履歴を返し、11/12一致・誤断定1件。版照合を加えると、旧応答の到着時には保留し、現在版の応答後に復元して12/12一致・誤断定0・適切な保留5/5だった。これは照会または観測の版が変わっても応答が届き得るという**文脈復元と判断・利用処理**の問題。旧応答に当時の観測や根拠が入っていても、現在の問いの回答になるとは限らない。修正は試験用評価器に適用。v1 Schemaと運用HTTPSの変更は行っていない。複数受信者との同時取得、全ての用途を1パケットにまとめた場合のバイト数は未評価。 [時系列入力と別記した期待値](fixtures/scene-selection-timelines.json) ・ [変更前後の結果CSV](../SceneTokenLogs/research-framework-review/selection-timelines.csv)

## データ分離と独立採点

設計用の表現比較と統合評価は異なる照会ID・時点を使った。保存Unity自動取得ログを直接照合すると、セッションID、時計ID、時刻、観測IDなどを除いた23観測の順序・内容のハッシュは同一だった。再取得された同じ収録シナリオが両方に含まれる。したがって保存11問の結果は**同一シナリオ内の再検証**。今回の5時系列は別の合成入力だが、作者は独立していない。正解・保留条件は評価用のJSONとして保持し、選択器には渡していない。 [重複監査](../SceneTokenLogs/research-framework-review/capture-overlap.json)

人・独立モデルに渡せるよう、方式名・作者期待値を外した40件（静的16件、動的24件）を用意した。各行には観測カットオフまでの入力、照会、候補応答を記録。対応表は採点後の照合用に分けて保存した。 [採点入力](../SceneTokenLogs/research-framework-review/independent-review.jsonl) ・ [記録用CSV](../SceneTokenLogs/research-framework-review/independent-response.csv)

採点手順・記入票・入力を[提出用ZIP](../SceneTokenLogs/research-framework-review/independent-review-submission.zip)にまとめ、対応表を含めていないことを確認した。作者側の内容点検では、位置の照会は観測14で回答可能、発話全文は開始マーカーだけで回答不能、古い工程状態の断定は時系列の観測更新と矛盾すると確認した。これらと異なり、時点2の保留は候補が利用できたデータや参照が届いたか分からなければ適切性を確定できない。採点手順で `unknown` を認め、独立採点の結果とは区別した。 [採点手順](independent-selection-review.md)

採点者は、候補を評価する前に根拠から期待値を記入する。値、時点、根拠IDのいずれかが一致しない断定は誤り。利用目的未定義、根拠が未観測、期限を超過した場合の保留は適切とし、根拠と期限がそろったのに答えが得られない場合は復元失敗とする。観測から採点できないときは不明の理由を記録する。優先して独立に採点するのは、工程の途中状態、撤回・更新された担当、根拠の出所、発話全文の欠測、更新待ちの旧応答。人または独立モデルとの一致率は実際の採点後に計算する。

次に独立作業で確かめる条件は、異なる工程定義と異なる収録者、判断期限の実測、参照が失敗したときの作業継続、用途を確認する通信の実費。実機・外部LLMは保留。A・B・Cへの対応は[評価・改善台帳](research-evaluation-register.md)に記録した。

```powershell
$observations = 'SceneTokenLogs/collaboration-v1/unity-recheck/capture/source-observations.jsonl'
$static = 'docs/fixtures/scene-selection-heldout.json'
$timeline = 'docs/fixtures/scene-selection-timelines.json'
$output = 'SceneTokenLogs/research-framework-review'
python -B Tools/compare_scene_selection.py $observations docs/fixtures/unity-observation-v1/automation-config.json $static "$output/selection-matched.csv" --matched
python -B Tools/test_scene_selection_timeline.py $timeline "$output/selection-timelines.csv"
python -B Tools/prepare_scene_selection_review.py $observations $static $timeline $output --design-observations SceneTokenLogs/review-20261120-v1/capture/source-observations.jsonl
```
