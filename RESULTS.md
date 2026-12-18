## 2026-12-17　PC支援とUnity形式の結合確認

[4層の契約・根拠・測定・残課題](docs/pc-guidance-continuity-20261217.md)。誤部品・誤取付先と模擬姿勢差の案内、逐次予測、履歴照合、Unity形式への発話挿入と再開を確認。実Whisper・Ollama、Edge 2画面、HTTP 1,200更新。Python 559/559（55.258秒）。C# 47ファイルは単体コンパイル成功。暫定96/95/65/79/78、均等平均82.6%。長時間のメモリ、Unity PlayMode、実マイク、Quest、実LANは未確認。研究評価は保留。

# 最新結果は [RESUME.md](RESUME.md) とこのファイル末尾の「incremental capture and scheduled rates」節を参照。以下は時系列記録。

# Latest AI and speech integration result (2026-12-16)

- Qwen3 free-form output was truncated or echoed the utterance. The runtime now requests constrained structured interpretation and validates it before rendering a fixed grounded clarification. Actual local result: `target=magnetic-leg`, `problem=attachment_rejected`, `cause=unknown`, `missing=position_or_orientation`, `action=clarify`.
- A browser run completed the same-session PC sequence through expert approval, learner hint, correct attachment, and post-action Token record. The record states that attachment followed approval; it does not claim support caused success.
- Initial AI-0…AI-5 probe with identical prompt/schema and one synthetic case: field matches out of 3 were 2, 3, 2, 3, 3, 3; user JSON bytes were 82, 164, 241, 362, 496, 566. AI-0 guessed the part without observed evidence; AI-2 missed the rejection; AI-3 onward identified it and left cause unknown. This is a development probe, not a model accuracy estimate.
- Local ASR transcript path now appends speaker-attributed speech events into the integrated Token. Transcript insertion was verified with a mocked recognizer; no real mic capture or ASR utterance was tested.
- Direct expert text instructions and PCM duplex are already wired and their regression tests pass.
- Full suite: **504 passed**. Detailed report: `docs/ai-support-audio-integration-20261216.md`.

# Latest integration result (2026-12-16)

## PC real-time integration pass

The current expert browser view is projected from the integrated Token and updated on live PC workbench changes. A simulated learner grab/rotate/rejected attachment was reflected in the expert 3D-style canvas; the event ID/sequence and observation-gap state were visible. This validates the PC browser path only.

Checkpoint selector/document tests cover 255, 256, 257, and skipped 255→257. An injected missing-delta-base error recovered through the Checkpoint route and restored the current sequence. Long-session figures (100k: 21.305 MB delta only; 35.103 MB checkpoint+delta; 663,659.243 MB full replay) come from the prior deterministic JSON benchmark, not from sustained integrated-token HTTP traffic.

Periodic/event/hybrid HTTP replay (checkpoint interval 4): drone 42,011/86,636/58,241 B over 6/17/9 updates; panel 23,887/62,398/62,398 B over 5/20/20. Every original observation replayed. High urgent-event frequency prevented panel hybrid coalescing. This was the existing collaboration-preview wire protocol, kept separate from integrated-token PC transport.

Full Python suite: **499 passed**. Unity Editor/Quest/two-device/real audio/AI and integrated 100k memory/RSS are not verified. Full details: `docs/realtime-integration-pass-20261216.md`.

## 2026-12-16 follow-up

Actual PC receiver over existing 60-case regression (five projections, 300 input rows): candidate output B 0/60, C 5/60, D 15/60, E before parent retrieval 15/60, F 15/60; errors 0. These are candidate counts, not accuracy. Candidate families in D were ten pose-offset cases and five observed rejection cases. B restored the present-state payload in 60/60 but marked history/workflow unavailable. C–F had history available in 60/60; workflow requirement data remained unavailable in the fixture set. Issue facts were detectable in B/C/D/E/F: 0/10/25/25/25 cases per condition.

The evaluator-only query projection was correct on all answerable cases (B 10/10, C 25/25, D 50/50, E/F 55/55), with five fundamental ambiguities appropriately abstained in every condition. This remains a synthetic regression and is not production support accuracy.

JSON totals including scoped detail exchanges: B 87,880 B; C 91,287 B; D 95,456 B; E 100,035 B (4,579 B exchanges); F 98,565 B. E is 1,470 B above F under this fixture/projection.

Latest end-to-end count demo: before retrieval `needs_more_information`; after receiving one complete, target-scoped grab event, candidate `magnetic-legの把持記録は1回です。`; approved hint `脚の把持記録は1回です。` with evidence IDs retained. Request 461 B, response 553 B (including completeness/filter coverage), total 1,014 B, single localhost client timing 10.97 ms. Artifact: `detail-support-loop-count-demo-6.json`.

Integrated delta and checkpoint route are now connected to the PC loop and covered by unit/HTTP tests. The 256-operation boundary itself, loss recovery, and two-device transport remain unverified. Full suite: 496 passed. Detailed excerpts and caveats: `docs/system-integration-regression-20261216.md`.

The runtime/evaluator mismatch is partially reduced by the common core in `Tools/scene_token_interpreter.py`. The 60-case structured regression remains 55/55 answers on the 55 F-answerable items for E/F, with five correct fundamental abstentions. The live standalone process is not equivalent: across five projections (300 rows), B/C produced 0 candidates and D/E-before-retrieval/F produced 10/60 candidates each; these were explicit pose-relation cases. The remaining 50 per projection safely report missing information. Do not present structured-evaluator scores as production support accuracy.

Scoped detail retrieval is now on the actual PC support path. In a synthetic question, pre-retrieval interpretation abstained; HTTP returned the one matching `grab` event (442 B request, 422 B response), the Token was enriched and reinterpreted, and the system proposed “magnetic-legの把持記録は1回です。” with evidence IDs. The PC loop approved and stored a hint. A simulated timeout stayed abstained. One localhost run only.

All Tools tests now pass: 490/490. This supersedes the old 487-test status with two failures below; the old record is retained as history. Full system details, actual Token excerpt and limitations are in `docs/runtime-interpreter-integration-20261216.md`.

# 2026-12-16　F2 + S5統合・根拠保持方式の開発評価

S5の誤対象1件と誤棄権1件を分析し、否定訂正の一般規則と、把持/拒否根拠が競合する場合の棄権を追加。明示的な現在指示がある場合は現在対象を優先する。既存20合成例の再実行は20/20だが、調整に使用したため開発結果。新しい有効性評価とは扱わない。

F2 operation target-order spineと発話context summaryをF2 schema `/2` に統合し、PC receiver JSON `/2` とUnity DTOへ伝搬。根拠表現の開発比較（F2順序fixtureと発話fixtureを別々に合成結合）では参照11,577 B、自己完結12,225 B、cache+digest12,306 B / 20件。初期root共有費用740 Bを加えると参照方式12,317 B。cold cache取得成功は9往復・13,912 B、取得不能では誤対象なしで11/20完全一致（未解決根拠の対象を棄権）。実ネットワークではない。

operation-order spineは合成10,000操作で350,263 B、JSON直列化中央値1.956 ms/p95 2.714 ms。長期保持は線形に増大するため、履歴チェックポイント・圧縮・範囲取得を検討する。詳細は[根拠保持結果](docs/speech-evidence-retention-v1-results.md)。

# 2026-12-16　発話対象Scene Token構成 S1〜S6比較

新規の作者作成合成20例で比較。S1〜S6の定義と採点を固定してからケースを作成した。完全一致はS1 10/20、S2 14/20、S3 11/20、S4 14/20、S5 18/20、S6 16/20。S5は対象precision/recall 91.7%/91.7%、誤対象1件、平均JSON 256 B。S6はrecall 83.3%、誤対象3件、平均312 B。S5はこの条件で高い性能だが、S1より大きく、圧縮した最小構成とはいえない。外部イベント台帳がない模擬条件ではIDだけのS5根拠を検証できず、完全一致は50%に低下。イベント本体を同梱するS3/S6は参照可能だが容量が増える。実通信・実音声・人・AI比較ではない。全結果・条件・ハッシュは[比較結果](docs/speech-context-comparison-v2-results.md)。

比較試作v1/v2はS2/S4入力の定義不一致を検出した探索結果として保存し、正式集計から除外した。Unity指定版6000.0.58f2のライセンス復旧待ちは変わらず。PC上のPython比較のみを実施。

# 2026-12-16　F2発話対象コンテキスト・合成パイロット

明示的部品名だけでは対象を選べない発話を、観測された把持/拒否イベントで補うルールを追加。複数拒否が異なる対象を指す場合は棄権する規則を加えたv2合成14ケースでbaseline 9/14、F2 context rule 14/14、誤選択0、文脈推定イベント根拠5/5。Token JSON 24,212 B→27,126 B (+2,914 B、+12.04%)。ルール関数のみの中央値1.4 µs、p95 2.0 µs。作者作成合成セットで、作業者データ、第三者ブラインド、独立したAI支援評価ではない。 [v2結果票](docs/f2-speech-target-context-v2.md)、生出力 `SceneTokenLogs/speech-context-20261216-071023-48cc5e4b/`。旧12例v1は開発履歴として維持。

Unity指定版`6000.0.58f2`でscript build/domain reload成功。Editor testsは有効ライセンスがなく未開始(exit 198)。`2022.3.62f3`に切替えていない。詳細はHANDOFF/ISSUES。

# 2026-12-16　F2のPC支援経路・Unity receiver payload接続

既存のPC loopとUnity recorder bridgeを拡張した。各受信snapshotにF2の部品別操作target順序と証拠IDを含め、受信側Unity JSONへ伝搬する。誤取付拒否から支援承認、正取付と履歴記録までの合成PC Trial統合テストは成功: support loop 9/9、独立receiver 3/3、F2 composition 7/7。人による有効性や実機性能を評価した実験ではない。

Unity 6000.0.58f2のC# script build/Domain Reloadは成功。Unity EditMode/PlayMode testは未実施。Batch testはライセンス不足 (No valid Unity Editor license; exit 198) でテスト開始前に終了。Quest動作、二端末通信とは記録しない。詳細は [PC支援統合ノート](docs/pc-support-integration.md) と [次回引き継ぎ](HANDOFF.md) の先頭。

# 2026-12-16　配架・展示と復旧試験

[評価結果・分布](docs/placement-results.md) ・ [保存した採点データ](docs/fixtures/placement-v1/run-20261216.json) ・ [復旧80試行](docs/recovery-benchmark.md) ・ [Unity表示](docs/receiver-unity.md)

新規の配架・展示16例96問で全量96、要約80、毎回照会96正答。追加の画材整理8例48問はそれぞれ48、40、48正答。4対で途中の対象を区別できない。毎回照会のバイト数は前者で1.2%減、後者で7.9%増。対象の役割を明記した効果は確認できなかった。

下段の卓上16例192問とE1の64試行832問は過去の結果。新しい分母・削減率に含めない。

# 2026-12-16　新規試験と再現結果の区分

新規は [卓上16例・13構成](docs/transfer-results.md)、[独立受信](docs/pc-receiver.md)、[字幕の確認](docs/pc-speech-target.md)。旧64試行・832問は12月15日と同じ設問・条件の再現。以下の25%削減を新規発見や独立検証に数えない。

PC支援の再確認は9更新、位置18件・回転7件・接続集合9件一致。AI承認と直接指示の計2件が解除され、描画通知中央値37.281 ms。SceneTokenLogs/pc-loop-20261216-141504-716727/audit.json と pc-loop-20261216-141446-435574/context-test.json に保存。

---

# 2026-12-16　Scene Token のPC探索試験

[固定条件](docs/e1-pc-plan.md) の32通りを2巡した。seed 20261215。各試行の最終観測から同じ13問に回答した。情報保持率はこの832問に対する正答率。欠落は回答不能として計上し、今回は誤答なし。

|構成|送信前JSON合計|状態 /512|イベント /192|回数 /128|保持率|処理中央値|
|---|---:|---:|---:|---:|---:|---:|
|state|56,843 B|512|0|0|61.5%|67.75 µs|
|history|90,795 B|512|192|128|100%|100.55 µs|
|summary|61,419 B|512|192|0|84.6%|86.20 µs|
|summary_count|62,379 B|512|192|64|92.3%|87.70 µs|

全体の把持回数だけを足しても上板の把持回数64問には答えられなかった。時刻と順序の復元はこの設問では評価できない。

同じ保存観測で各方式を一度予熱し、順序を巡回して各4回、方式ごとに計256回測定。投影、JSON符号化・復号、回答抽出を含む。共通の観測処理、ファイル入出力、ネットワーク、採点は除外。元の回答とバイト数を照合した。

## 部品別の追加比較

全方式に試行・時計・座標系・版などを加えたため、上表とは別に比較する。

|方式|JSON合計|正答|
|---|---:|---:|
|操作と拒否の履歴|106,091 B|832/832|
|要約と総把持回数|77,675 B|768/832|
|要約と部品別把持回数|79,595 B|832/832|
|総回数付き要約と上板の追加照会|92,459 B|832/832|

部品別集計は履歴に比べて26,496 B（25.0%）少なかった。追加照会は毎試行の要求と応答を含む。照会が少ない条件では大小関係が変わる。独立課題で再評価するまで一般化しない。

## PC双方向支援

Edgeの2画面でAI案の自動承認と直接指示を各1回確認。9更新で位置18件、回転7件、接続集合9件が元記録と一致。未解決の指示0件。ループバックHTTPのToken本文15,694 B、内部履歴照会245 B。初回を含む描画通知中央値39.381 ms。人の作業成績、画素精度、実機遅延は未測定。

模擬頭部・両手、完成形表示、音声往復、履歴照会を確認。制限環境で字幕が空になり、通常環境で再試行した。合成した「上板」を「上田」と誤認した。手入力の上板の質問には0回と表示。先読みの次行動は704機会中640回答、360正答。正解として支援判断に渡さない。

## 再現

リポジトリ直下で実行。後続2コマンドには最初の実行が表示した新規フォルダーを指定する。timing.json は上書き不可。

~~~powershell
python -B Tools/e1_pc.py
python -B Tools/e1_timing.py <新規出力先>
python -B Tools/e1_parts.py <新規出力先>
~~~

ローカル証拠は SceneTokenLogs 内の e1-20261216-140423-284488、e1-parts-20261216-140649-883544、pc-loop-20261216-140406-130091/audit.json、pc-loop-20261216-140521-304157/context-test.json。[ブラウザー手順](docs/pc-phase4-results.md) の --ready-browser と合成音声試験を使用。


# 2026-12-16 Long-session order-spine evaluation

- Implemented a bounded receiver model with delta sequencing, limited reordering, duplicate/conflict handling, session checks, monotonic checkpoint application, and explicit unavailability for order older than the retained 256-event tail.
- Ran synthetic comparisons at 100, 1,000, 10,000, and 100,000 operations. At 100,000 operations, cumulative payload bytes: full snapshot resend 663,659,243,382 B; delta only 21,304,721 B; fixed 256-event window resent each operation 3,411,742,581 B; checkpoint every 256 plus delta 35,103,150 B. Sender archive: 13,304,821 B; receiver checkpoint+tail: 35,487 B; max single delta: 217 B. These are compact JSON payload counts, not real network/RSS measurements.
- Receiver tests: 6/6 passed for reordering, duplicate/conflict, gap recovery, session isolation, checkpoint no-rewind/validation, and expired old-history query.
- Root evidence comparison remains the same 20-case development set: all three modes 20/20 with root available; on missing root and failed lookup, reference/cache abstain on 9 targets and score 11/20, while self-contained mode retains roots in the token under the modeled assumption. Independent evidence not established.
- Report: docs/long-session-scene-token-v1-results.md; raw metrics: SceneTokenLogs/long-session-sync/latest.json.
- Limitations: synthetic events only; prototype is not connected to pc-support/1, real HTTP/process transport, Unity, or two devices. The richer benchmark event wire format is not byte-for-byte comparable to the earlier F2 350,263 B/10,000 spine fixture.


# 2026-12-16 Integrated Scene Token contract prototype

- Added scene-token-integrated/1, a four-layer common projection that retains the existing Unity observation, scene-token-collaboration/1, and pc-support/1 input wires.
- Added adapters for Unity packets via the existing collaboration adapter, collaboration tokens, and PC support snapshots. PC adaptation carries F2 target_order and speech_context/summary. Missing event history/evidence body is explicitly not_acquired rather than assumed present.
- Added checkpoint attachment to the common view with session validation, contiguous tail validation, monotonic checkpoint sequence, operation counts, checkpoint state, digest ID, and based_on_token_id. It does not implement live checkpoint delivery.
- Added optional pc_receiver.py --integrated-out sidecar. A subprocess test read a pc-support/1 JSONL message and atomically wrote the canonical projection. Existing --unity-out remains a mutually exclusive legacy output.
- Relevant tests: integrated contract 5/5; PC receiver process suite 4/4 (including 105-message legacy process regression). The JSON Schema document parses as JSON and Python contract checks passed. No jsonschema validator package is installed, so full Draft 2020-12 validation was not run.
- Scope limits: no Unity C# parser for integrated schema, no live delta/checkpoint PC transport, no Quest/two-device test, and no independent research evaluation. See docs/scene-token-integrated-v1.md.


## 2026-12-16 Integrated token PC transport follow-up

- `pc_support_loop.Session.send()` now posts the canonical integrated snapshot to `/integrated-token` over the existing localhost HTTP connection. The receiver validates the common contract, verifies it matches the current captured session snapshot, restores a structured receiver view, and provides that view through `/state`.
- A persistent standalone receiver subprocess now receives only the integrated JSON line. It derives the support fact and the inference input from the token. The parent still keeps `pc-support/1` for browser display/compatibility and checks snapshot equality, but does not use that source view to derive the fact. A count question with unavailable operation counts produces a need-more-information response and makes no history-fetch request.
- Added `restore_integrated_view()` and aligned the JSON Schema required transport fields with the Python contract. Optional development dependency is listed in Tools/requirements-schema-validation.txt; jsonschema 4.26.0 was installed in the user Python environment for this validation run.
- Verification: Draft202012 schema self-check and valid/invalid token tests passed; integrated contract 6/6, PC support loop 14/14, PC receiver 4/4. Test loopback uses the synthetic PC workbench, not two physical devices.
- Captured one synthetic scenario (grab, rejected mount, deictic utterance) over the localhost integrated-token route: integrated JSON 4,873 B; logged request+response body 8,453 B; one observed sample round trip 2.306 ms; receiver restored sequence 12, scene, speech, and one failure. This is a single same-PC synthetic run, not a network performance study.
- A real local generated token was emitted in the execution report. No Unity runtime, two-PC, Quest, or live delta/checkpoint result is claimed.
- Standalone receiver result from the same synthetic utterance: target inference `magnetic-leg`, basis `current-observed-operation`, evidence IDs `/12` (utterance) and `/7` (operation); rule candidate `脚について、確認したい点を教えてください。`; `approval_required=true`. This does not assert a failure cause or issue an unapproved work command.


## 2026-12-16 Integrated information-layer and support probe

- Corrected the PC adapter's layer boundary: `base.state.scene` no longer carries the rolling event list, and no longer duplicates speech under base. Unit checks confirm that a base-only projection does not expose the utterance/refusal through a duplicate field.
- Added a shared deterministic support-candidate function so the legacy A baseline and integrated B–D variants use the same candidate generator after fact extraction.
- Ran one author-created synthetic development case through A–D. A (`pc-support/1`) and D (base+history+situation) both resolved `magnetic-leg`, matched the expected level-2 clarification, and carried all expected evidence IDs. B (base only) and C (base+history) abstained at specificity level 0. Compact input sizes were A 2,830 B, B 2,469 B, C 2,725 B, D 3,984 B. Median Python projection+receiver times across 40 repetitions were A 0.059 ms, B 0.105 ms, C 0.116 ms, D 0.159 ms; these exclude HTTP/model time and are one-case diagnostics.
- E (on-demand detail) and F (all observations) are explicitly `not_evaluated`: this fixture has no detail archive/response and no complete observation archive. No conclusion is drawn about those conditions.
- A matched local Qwen3 4B call received the same token-derived fact as the rule baseline. It returned the learner's original utterance `これが入らない`; the grounding/format gate rejected it (`repeated_learner_utterance`), so no AI candidate was issued. The rule candidate identified the observed refusal and asked whether position or orientation needed checking. This is one synthetic prompt, not a model-performance estimate.
- Affected tests after these changes: integrated contract 6/6, PC support loop 14/14, PC receiver 4/4, integrated layer probe 2/2, and existing general information-ablation suite 10/10. Total targeted tests: 36/36.
- The fixture and answer labels are separated. It is an author-created single-case development probe, not a held-out or third-party evaluation. The source snapshot remains in the parent compatibility path; the receiver subprocess itself receives only integrated Token JSON.

## 2026-12-16 On-demand detail protocol and A–F probe

- Added `scene-token-detail-request/1` and `scene-token-detail-response/1` in `Tools/scene_token_detail_protocol.py`. Requests bind session ID, token ID, sequence, requested fields, and a deterministic request ID. The receiver rejects mismatched token/sequence/request and field sets. The sender-side fixture adapter alone reads the archive; the receiver is given only the correlated response applied to an integrated Token.
- Extended the same single synthetic development case from A–D to A–F. E requests `events` and `evidence`; F carries all fixture observations available at the captured timestamp in one integrated Token. This is an offline protocol simulation, not separate-process/HTTP detail transport.
- A–F target outcome: A correct, B appropriate abstention, C appropriate abstention, D correct, E correct, F correct. All correct target assertions included the required evidence IDs. All positive candidates remained approval-gated. No false candidate or inappropriate abstention occurred in this one case.
- Compact UTF-8 payload sizes: A legacy input 2,830 B; B 2,469 B; C 2,725 B; D 3,984 B; E initial D Token 3,984 B + request 292 B + response 996 B = 5,272 B; F full-observation integrated Token 5,907 B. E/F produced the same level-2 candidate as D, so detail was unnecessary for this specific question and cost 1,288 B over D for E, 1,923 B for F. A differs in wire schema and is not a like-for-like size comparison.
- Median in-process receiver time, 40 repeats: A 0.0595 ms, B 0.1048 ms, C 0.1156 ms, D 0.1573 ms, E 0.1730 ms, F 0.1918 ms. E/F medians cover receiver interpretation only, not request/response time. No HTTP, link, or round-trip delay is claimed.
- Gold annotations separately mark B/C as expected abstentions. Their safe abstention is scored separately from target accuracy; no target is counted as correctly resolved when the receiver abstains.
- The Qwen3 4B negative result in the prior section remains unchanged: it echoed the learner utterance and was rejected. This new probe did not re-run the model.
- Tests now pass: integrated contract 6/6, support loop 14/14, PC receiver 4/4, layer/detail protocol probe 5/5, information-ablation 10/10 (39/39 total). `git diff --check` exits successfully; it reports existing line-ending conversion warnings.
- Limitations: one author-created synthetic case, no 12-scene corpus yet, no independent holdout, no real retrieval endpoint or failure/timeout simulation, and no Unity, two-PC, audio, Quest, or human support evaluation.
- Measurement correction: the first E/F harness revision timed A without candidate generation while B–F included it. Run 7 fixes the A timing path to include the same candidate generator. Use run 7 as the comparable timing record; earlier run folders are retained as iteration history.
- Corrected medians (40 repeats; all conditions include fact extraction/receiver interpretation and candidate generation, but E excludes request/response I/O): A 0.0607 ms, B 0.1054 ms, C 0.1164 ms, D 0.1597 ms, E 0.1768 ms, F 0.1958 ms. Sizes/outcomes are unchanged.

## 2026-12-16 Twelve-scene A–F development matrix

- Added 12 separate author-created development cases spanning normal pose, wrong part, position error, orientation error, operation order, repeat failures, stall, deictic speech, speech/operation target conflict, unresolved multi-target speech, past-operation lookup, and post-support state. Inputs and gold answers are separate JSON files; the receiver/evaluator's `solve()` receives only the condition projection and shared query/task context.
- Required-layer assignments were fixed in the answer file: base 2 cases; history 3 additional cases; situation-dependent 5 additional cases; detail 1 additional case; 1 case unanswerable even with full observations. This prevents D from being optimal by construction.
- A–F results (answerable items correct / answerable items; safe abstention cases are counted separately): A legacy-shaped projection 11/11, B base 2/2, C base+history 5/5, D through situation 10/10, E detail 11/11, F all observations 11/11. Every condition correctly abstained on the one fundamentally ambiguous case. B/C/D additionally made 9/6/1 appropriate information-limited abstentions. No inappropriate abstention or unsupported assertion occurred in this constructed matrix.

## 2026-12-16 Frozen protocol, synthetic holdout v3, and detail HTTP

- Froze dev-v3 evaluator, schema, labels and result before authoring new archetypes from scratch (no copying the development-case objects). The holdout has 60 cases (12 scenario classes × 5), with separate labels. It is synthetic and author-created, not third-party or human evaluation. Pilot v1/v2 are retained as superseded development pilots; v1 had a mislabeled near-aligned negative control and v2 was generated by varying dev templates.
- Reused the frozen A–F scoring implementation. Among 55 cases answerable from F, correct answers were A 55/55, B 10/55, C 25/55, D 50/55, E 55/55, F 55/55. Five fundamental ambiguities correctly abstained for all. B's 60/60 overall correctness includes 45 information-limited abstentions and five fundamental abstentions; common-denominator coverage is the meaningful measure.
- Sum of compact JSON payload bytes: A 20,649 B; B 87,880 B; C 91,287 B; D 95,456 B; E 99,402 B; F 98,565 B. E made five scoped requests and is 837 B above F. Synthetic payload accounting only. A is a legacy-shaped projection, not the production `pc-support/1` serializer.
- Ran 300 B–F inputs through the actual standalone receiver process: all returned `needs_more_information`, specificity 0. The scenario-layer vocabulary does not map to the runtime interpreter's current support facts. Structured-oracle results are not production support performance. A legacy input is not accepted by the integrated-only receiver; E was sent before detail retrieval.
- Added a loopback HTTP `/detail-request` route. A separate receiver-side Python process requested the `grab` event for `magnetic-leg`, received and applied one correlated event: request 435 B, response 421 B, 856 B total; client-observed localhost time 27.77 ms; server processing 0.101 ms. One smoke run only, not a latency distribution or two-device measurement. Stale-token rejection and duplicate response application are covered.
- 25 targeted tests passed. A full Tools suite run executed 487 tests but had two failures in existing PC context expectations (`test_burst` received no fact after the final move; `test_target_and_history` expected a `1回` answer while current behavior asks for confirmation because the count is absent from the token). Timeout, forced detail failure, reconnect, and feeding retrieved details into runtime support remain unverified. The endpoint reads sender-side rows only to answer the explicit scoped query; the receiver process cannot access those rows.
- Reproduction: `python Tools/compare_operational_receiver.py`; `python Tools/run_scene_token_detail_http_demo.py`; `python -m unittest Tools.tests.test_integrated_scenario_matrix Tools.tests.test_scene_token_holdout Tools.tests.test_pc_support_loop -v`; verify the manifests in the dev-v3 and holdout-v3 fixture folders.
- Aggregate serialized bytes / normalized semantic content bytes: A 3,385 / 2,557; B 17,566 / 1,166; C 17,956 / 1,457; D 18,642 / 2,174; E 19,420 / 2,284; F 19,109 / 2,557. A is explicitly a compact legacy-shaped projection, not the production `pc-support/1` serializer. Wire size differences therefore include schema-envelope overhead; query/task context is excluded equally.
- Scoped detail query on S11 requested operation events for `gear-C` at or before sequence 7 and six named fields. It returned only event S11/e6; later event S11/e8 was excluded. One request was made. E aggregate bytes exceeded F by 311 B in this matrix because the request/response exchange adds overhead.
- D recovered position and orientation mismatches and emitted structured target corrections (0.36, 0.10, 0.20 m; yaw 90 degrees), level 4 under the provisional scale. These are structured synthetic-rule outputs, not validated real-world instructions.
- Median structured rule evaluation time across case medians: A 0.0014 ms, B 0.0005 ms, C 0.0006 ms, D 0.0014 ms, E 0.0014 ms, F 0.0014 ms. p95/max are across twelve case medians. These figures exclude schema validation, JSON parsing, process/HTTP I/O, network latency, and local AI; they are microbenchmark diagnostics only.
- Saved fixture and actual D Token/E request-response example: `docs/fixtures/integrated-scene-scenarios-dev-v3/`. Tests: scenario matrix 7/7; all related suites 46/46. JSON fixture/result parsing passed.
- Limitations: authored synthetic cases; the rule evaluator implements the declared question templates and is not the production support loop, LLM, independent annotation, or human evaluation. The 12/12 policy-correct counts are not a 100% support success claim: abstentions are included when required information is absent. Need new frozen evaluation data, real retrieval transport, Qwen/hybrid comparison, Unity/audio/two-device/Quest/human validation.

## 2026-12-16 — Local AI context comparison and Unity replay bridge

- Ran AI-0…AI-5 over the existing 12 author-created development scenes using local `qwen3:4b`, one request per case/condition (72 total). Gold and task queries were excluded from inputs. Raw outputs and a separate corrected post-hoc scoring artifact are saved; inference was not repeated for rescoring.
- Total projected input bytes / mean input tokens per request / median wrapper time: AI-0 520 B / 93.8 / 673.0 ms; AI-1 602 B / 100.7 / 594.7 ms; AI-2 1,145 B / 113.8 / 625.5 ms; AI-3 2,162 B / 137.2 / 620.2 ms; AI-4 2,809 B / 153.4 / 636.4 ms; AI-5 2,809 B / 153.4 / 612.0 ms. One run per cell; no variability estimate.
- No condition got a fully correct target/problem/cause/action tuple on its design-answerable cases. For AI-3, target was correct 6/10, problem 1/10, action 2/10; AI-4/5 were 8/11, 1/11, 2/11. Cause labels are `unknown` because the gold data lacks physical-cause annotations. AI-4/5 are the same projection in this fixture.
- Actual S03 AI-3 input contained current position `[0.3,0.1,0.2]`, target `[0.36,0.1,0.2]`, and evidence `S03/e-position`. Output identified `position_misaligned` with the evidence but selected `no_action`; this is a negative result for support-policy generation.
- Existing 23-record `unity_pc_automation` observation log replayed through the existing adapter to a validated integrated Token, final sequence 23, 26,902 B. Not a live Unity Editor, Quest, or network test.
- Existing prerecorded WAV/recognition hashes match. Fresh ASR was not executed because PowerShell denied loading the ASR script under current policy; security settings were left unchanged.
- Full Python suite: **511 passed**. Protocol, examples, and limitations: `docs/ai-context-comparison-dev-v1.md`.
# Latest integrated demo result (2026-12-16)

See `docs/integrated-demo-20261216.md` for the full system path, actual screenshots and excerpts. One simulated PC browser session completed grab → rotate → rejected attachment → utterance → Qwen3 output validation → grounded rule fallback → expert approval → learner hint → successful socket attachment. Qwen3 model label: `qwen3:4b`; its actual output repeated `これが入らない`, was rejected (`repeated_learner_utterance`), and took 0.32 s model-reported / 336.08 ms wrapper elapsed. The expert approved: `脚のboard-slotへの取付拒否を確認しました。位置と向きのどちらを確認しますか？` with speech/grab/rejection event IDs.

The next integrated Token (sequence 21) contains an observed support record with `result=attached_after_approval`, target part `magnetic-leg`, result event `/19`, and `causal_effect=not_established`; the state shows the part attached to `leg-socket`. This only shows temporal sequence, not that support caused success. Full Python suite: **500 passed**. Human study, real audio, Unity, Quest, and two-device network remain unverified.

# Latest result (2026-12-16): incremental capture and scheduled rates

Details and scope are in `docs/incremental-unity-transport-20261216.md`. On 1,000 updates, incremental projection equaled full replay; projection median 0.721 ms, sender median 45.051 ms / p95 66.495 ms; update-route body 3,051,247 B. Including 1,001 expert `/state` polls raised total body to 12,302,579 B (polls 9,251,332 B). 10,000 updates: body 31,521,891 B, capture median 199.222 ms / p95 384.681 ms, send median 221.721 ms / p95 421.222 ms, projection matched full replay, external RSS peak 262,942,720 B. 1/5/10/20 Hz short localhost test processed 8/8 each. Full Python suite: 519/519 passed. Unity same-PC bridge is coded but not Unity-compiled or runtime-tested.
