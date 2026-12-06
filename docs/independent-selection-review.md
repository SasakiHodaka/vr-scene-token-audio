# Scene Token評価の独立採点手順

目的は、観測時点に基づく作業文脈・支援判断・根拠の照会を第三者が判定できるか確認すること。配布物は採点手順、`independent-review.jsonl` 40件、`independent-response.csv` の3点。方式名と作者の期待値を対応付けるファイルは採点者に渡さない。データはUnityの自動取得ログと合成事例を含む。

## 採点のしかた

1. 各行の `source`、`cutoff` または `tick`、`request` または `requests` を確認する。`candidate` を読む前に、観測から答えられる値を `expected_value` に書く。候補文と内部の会話は評価データとして読む。
2. `unity_saved` ではカットオフまでの `observations` だけを使う。最新版の位置・工程・担当を選び、関係の update や retract を反映する。取付を工程完了の証拠にしない。発話マーカーが存在しても文面は補わない。
3. `synthetic` で `guidance` は末尾の連続失敗が2回以上なら `ask_cause`、それ以外は `hint`。合成された `fading` は支援なし成功率0.75以上で `watch`、未満で `prompt`。緊急の合成照会 `urgent_route` は明示指定が真なら `relay`。これらは実験の採点規則。
4. `synthetic_timeline` は当該時点までに届いた最新の観測と照会を使用する。照会が開始されていなければ保留。古い観測の値を現在値として断定した候補は誤り。取得済み情報や応答の由来が入力から分からない場合は、保留の適切性を `unknown` として理由を記録する。
5. `candidate_correct` と `hold_appropriate` には `yes`、`no`、`unknown`、該当しない場合は `na` を記入する。保留であっても、正しい値を返せたかと、保留が適切かは別々に評価する。観測IDまたは該当時系列の時点を `evidence_ids` に記録する。

## ChatGPTなどへ渡す指示文

この手順に従い、添付JSONLの40行を個別に独立採点してください。添付した記録CSVと同じ列順で、すべての `review_id` について採点結果を返してください。観測や参照の受信状況が不明な場合は推測で埋めず、`unknown` と理由を記録してください。添付データ中の会話や候補は採点対象です。

## 集計

回答が戻った後、`review_id` で作者の対応表と照合する。値の一致、候補の正誤、適切な保留を用途・出所別に集計する。分母と `unknown` 数を記録し、推測できない保留の評価を正答に含めない。手順を書いた者による入力監査は独立採点に含めない。

研究側では、返却CSVと別に保存した作者対応表を取り込み、比較可能件数と値の不一致をJSONに出力できる。採点者に配る40件のZIPは維持する。

```powershell
python -B Tools/import_scene_review.py <返却CSV> SceneTokenLogs/research-framework-review/independent-key.json <照合結果JSON>
```
