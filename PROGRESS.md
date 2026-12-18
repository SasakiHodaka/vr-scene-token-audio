# Current project status ? 2026-12-19

Latest verified snapshot: [progress report](docs/progress-20261219-latest.md), [visual chart](docs/progress-20261219-latest.svg), and [resume notes](RESUME.md).

- Project estimate: **90.5%**; pre-device target **92.6%**. Estimates were not raised this session.
- Python: **632/632 passed** (68.878 s).
- C# standalone compile and DTO/stub checks passed; this is not Unity Editor, PlayMode, or Quest validation.
- Local Ollama synthetic PC smoke completed for drone and panel-kit.
- Register counts: 221 declared parent tasks; visible checks 58/61 (3 open, 160 unenumerated); separate research checklist 92/191; separate evidence ledger 224 rows.
- Current blockers: Unity execution/Quest, remote LAN transport measurement, and hardware validation. Final research evaluation remains held.

---

## 2026-12-17　PC支援とUnity形式の結合確認

[4層の契約・根拠・測定・残課題](docs/pc-guidance-continuity-20261217.md)。誤部品・誤取付先と模擬姿勢差の案内、逐次予測、履歴照合、Unity形式への発話挿入と再開を確認。実Whisper・Ollama、Edge 2画面、HTTP 1,200更新。Python 559/559（55.258秒）。C# 47ファイルは単体コンパイル成功。暫定96/95/65/79/78、均等平均82.6%。長時間のメモリ、Unity PlayMode、実マイク、Quest、実LANは未確認。研究評価は保留。

# 最新状況は [RESUME.md](RESUME.md) とこのファイル末尾の「incremental capture and Unity bridge」節を参照。以下は時系列記録。

# 2026-12-17　推論キャンセル・Session終了修正

- 原因：古い拒否イベントのQwen HTTP要求が同期workerを塞ぎ、新しい発話の候補生成待ちを遅らせていた。HTTP timeoutは240秒。停止中に要求が戻ると一時フォルダーへログ書き込みを試みる競合もあった。
- 実装：新Token受信時に実行中推論のcancel eventを通知し、Ollama HTTP接続を閉じる。推論終了後のstale判定にSession終了を含める。`stop()`は推論をキャンセルして解析workerを5秒までjoinし、終了しなければ明示エラーを返す。
- 回帰：古い推論要求中に次の発話を受信する試験を追加。最新発話の候補生成とworker終了を確認。
- 検証：キャンセル・停止中キャンセル・HTTP接続closeを含む関連試験成功。全Python suite **521/521成功、50.085秒**。問題の候補待ちテストも成功。
- 制限：実Ollama socket close、継続的な高負荷下の複数Session切替、Unity/Questは未検証。今回の修正だけでは進捗率を引き上げない。開発全体は68%暫定のまま。
- 次：Scene Token情報項目・履歴保持・必要時詳細取得の実装契約を確定し、F2処理の増分化へ進む。大規模な比較実験は行わない。

# Latest AI and speech integration pass (2026-12-16)

- Replaced free-form Qwen3 candidate text with constrained fields (`target`, `problem`, `cause`, `missing`, `action`). The live local model returned `magnetic-leg / attachment_rejected / unknown / position_or_orientation / clarify`; the Japanese sentence is rendered from the validated fields and observed target.
- Actual browser run: learner grab → rejected mount → typed utterance → integrated Token → independent interpretation → Qwen structured analysis → expert browser approval → learner hint → correct socket attachment → next Token records the observed result, `causal_effect=not_established`.
- Added one-case AI-0…AI-5 local probe. Correct fields (target/problem/cause): 2/3, 3/3, 2/3, 3/3, 3/3, 3/3. Context-dependent input JSON: 82/164/241/362/496/566 B. Development probe only; n=1 per condition.
- Connected finalized local Windows ASR transcripts to the integrated Token event stream with speaker role, source, audio hash, duration, and unknown confidence. Only learner speech triggers question interpretation; coach speech is preserved without being treated as a learner question.
- Existing direct expert text-send and PCM duplex paths remain. Mock-ASR route tests pass. Physical microphone and live Windows ASR were not run.
- Full Python suite after changes: **504 passed**. Report and artifacts: `docs/ai-support-audio-integration-20261216.md`, `docs/pc-ai-context-probe-20261216.json`, `docs/pc-ai-support-live-smoke-20261216.json`.
- Still unverified: real microphone/ASR end-to-end, two-device audio/Token transport, Unity/Quest, human support efficacy, and generalization beyond the single synthetic AI probe.

# Current integration status (2026-12-16)

## Latest PC real-time integration pass

- Expert browser canvas and status now come from the received integrated Token projection (`scene-token-expert-view/1`), not the legacy snapshot fields. Browser observation confirmed coordinates, held state, and `attachment_rejected` changed as learner actions arrived. Still PC browser rendering, not Unity runtime rendering.
- Added Delta failure fallback to current-state Checkpoint and explicit 255/256/257 boundary checks. Injected missing-base recovery passed.
- Added periodic/event/hybrid(5 ms) to the existing HTTP replay comparison. Drone capture: 42,011 / 86,636 / 58,241 B (6 / 17 / 9 updates); panel capture: 23,887 / 62,398 / 62,398 B (5 / 20 / 20). All original observations were replayed. This is the older collaboration-preview wire protocol, not the integrated-token PC loop.
- Existing synthetic long-session benchmark rerun for 100/1k/10k/100k: Checkpoint+Delta totals 0.020/0.308/3.449/35.103 MB; at 100k the bounded receiver checkpoint/tail was 35,487 B. Not an integrated-token transport or RSS measurement.
- Full Python suite: **499 passed**. Detailed results and limitations: `docs/realtime-integration-pass-20261216.md`.
- Remaining: integrated-token sustained 100k replay/RSS, live reconnect on separate processes, Unity runtime, two PC devices, Quest, real speech, and support-effect evaluation.

## Latest run (2026-12-16)

- Common interpreter now exposes state, operation history, workflow availability, issue facts, support decision and support candidate separately. Runtime labels/case IDs are not inputs.
- Existing holdout regression, 60 cases × 5 B–F projections: receiver candidate rows B 0/60, C 5/60, D 15/60, E-before-parent-detail 15/60, F 15/60. These are candidate outputs, not accuracy; conditions are not compared as independent cases.
- State restoration was observed in 60/60 rows in all projections; history was `not_acquired` in B and `observed` in C–F; workflow requirements were not acquired in these fixtures. Actionable issues detected: B 0, C 10, D/E/F 25 per 60-case projection.
- Structured query projection scored 55/55 on the 55 answerable cases for E/F, with five fundamental abstentions. It remains an evaluator projection, not a runtime score.
- Scoped detail demo: request 461 B + response 492 B = 953 B; single localhost measurement 10.98 ms. A partial archive does not support total-count claims.
- PC loop sends an initial snapshot, then integrated deltas; it can attach a checkpoint when crossing a 256-sequence boundary. Delta and checkpoint routes passed PC tests; the 256-boundary long-run path and automatic resynchronization are not yet stress-tested.
- Full suite: **496 tests passed**. Record and actual outputs: `docs/system-integration-regression-20261216.md`.

- Shared interpreter is used by the independent integrated-token receiver and the 60-case structured regression adapter.
- Previous runtime and detail figures above are superseded by the Latest run section; their original result artifacts remain unchanged.
- Still unverified: runtime mapping for other task families, live reconnect/out-of-order transport, Unity Editor, two devices, Quest, real speech, human support effect.

# 2026-12-16　F2 + 発話文脈要約・根拠方式

- S5の既知の2不一致を誤対象/誤棄権に分けて分析。日本語訂正文の一般解釈、現在明示時の優先、指示語だけで把持/拒否が競合する場合の棄権を実装。旧20例で20/20となったが開発データであり独立評価ではない。
- PC支援ループのF2 schema `/2` に `speech_summary` を追加し、order spine + current target + held parts + rejection summary/ambiguityを観測根拠IDと共に受信JSON、Unity DTOへ伝搬。
- 根拠保持の合成開発比較: 参照11,577 B、root自己完結12,225 B、cache参照12,306 B。root sync表740 B。取得失敗/期限切れは安全に棄権。root保持、競合、expiry、session隔離のcache実装あり。
- 32対象を含む合成順序スパインstress: 10,000操作で350,263 B、直列化median1.956 ms/p95 2.714 ms。シリアライズのみで実通信・実作業時間ではない。
- Python関連 suite: 発話/PC支援/receiver 24件、Scene Token view 2件、観測パイプライン30件、evidence cache 4件、composition 7件の直接実行成功。Unity Editorライセンス未復旧のためC# runtime/EditMode/PlayModeは未実行。
- 詳細と再現は[根拠保持評価](docs/speech-evidence-retention-v1-results.md)、次は実データ/独立採点、ローカルAI比較、cacheプロセス間統合、長期spineチェックポイント。

# 2026-12-16　発話理解用Scene Token構成比較

- 実装：[S1〜S6比較器](Tools/research_task_speech_context_compare.py)、入力根拠イベントの整合検査、JSONサイズ・棄権内訳・処理時間・イベント参照不能条件の記録。
- 新しい合成holdout 20例で完全一致: S1 50%、S2 70%、S3 55%、S4 70%、S5 90%、S6 80%。対象precision/recall、誤対象数、正しい棄権、文脈サイズは[結果記録](docs/speech-context-comparison-v2-results.md)を参照。
- S5はこの条件でrecall 91.7%だが平均256 BでS1より大きい。根拠ID参照テーブルなしではS5を50%まで棄権させる。S6は詳細履歴を持つが誤対象3件。方式の一般的優位性は未確立。
- 既存14例、比較試作v1/v2とは独立した作問セットとして別管理。データ・規則は作者作成で非ブラインド。ローカル合成評価のみ。Unity実行、実通信、LLM、作業者評価はなし。
- 初回比較試作でS2/S4の入力が定義と一致しない点を発見。試作は探索扱いに留め、正式比較から除外。v2プロトコルに修正し、別fixtureで再実行。

# 2026-12-16　Unity非依存: F2からの発話対象解決

- F2に把持中のpart/evidence IDと直近の取付拒否part/target/event ID/timeを追加。発話内容と質問・正解ラベルはToken生成に使わない。
- explicit name優先。指示語 + 取付不具合語に限定し、一意な把持対象または5秒以内の拒否イベントから対象を解決。多重把持、ASR近似誤り、文脈なし/期限切れは棄権。候補根拠にはtranscriptと観測イベントIDを保持。
- 12件v1に複数拒否の反例を加え、曖昧な複数拒否を棄権するv2を実行: 明示名のみ9/14、F2文脈ルール14/14、誤選択0、推定イベント根拠5/5。JSON 2,914 B増 (+12.04%)。ローカル関数中央値1.4µs/p95 2.0µs。作者作成合成評価であり、独立評価・人評価・AI比較ではない。
- `receiver-unity.json`/`PcReceiverView` に把持状態と発話文脈も伝搬するよう拡張。関連Python試験は支援loop 10/10、発話target 6/6、receiver 3/3、Token view 2/2。
- Unity指定版は6000.0.58f2。Editorのscript build/domain reloadは通るが、ライセンスentitlement不足でEditor tests開始不能 (exit 198)。Hub/ライセンスは変更なし。2022.3.62f3もインストール済みだが指定版と違うため使用していない。

# 2026-12-16　F2をPC支援受信・Unity復元経路へ接続

- 実装　PC支援Tokenに観測イベント由来の部品別 target-order spine と根拠event IDを追加。Unity出力にも順序スパインを載せ、`PcReceiverView` が状態復元と同じsnapshotから読み取る。Recorder連携はInspectorで受信ビューにRecorderを割り当てる構成。
- PC模擬統合動作確認　誤取付→拒否イベント→F2/localhost HTTP→受信状態復元→決定的ローカル支援候補→承認→正取付→支援解除・履歴記録。Python: 支援loop 9/9、receiver 3/3、F2 composition 7/7。
- Unityスクリプトビルド/Domain ReloadはUnity 6000.0.58f2で完了。EditMode/PlayMode　未確認。Editor license entitlementがなく、テスト開始前に終了 (exit 198)。ライセンス状態は変更していない。実行環境での二端末・Quest・実FBX全機体復元も未検証。
- 実験結果のF2優位性は既存の合成ホールドアウト範囲に限定。今回の統合テストは新しい人対象評価・性能評価ではない。

# 2026-12-16　配置・履歴復旧・Unity受信

- 実装と動作確認　独立受信のUnity出力、32 IDの再生、連続配送の照合と再送。Python 424/424、Unity EditMode 72/72、PlayMode 27/27。直前のPlayModeでブラウザーのhold待ちが1件失敗し再実行で通過。失敗ログも保持した。
- 性能評価　[オフライン配置](docs/placement-results.md) と [PCパイプでの復旧](docs/recovery-benchmark.md)。実作業者への有効性は未実証。
- [191件](docs/masters-checklist.md) 89→92、[優先31件](docs/priority-31.md) 21→22、[重点24件](TASKS.md) 15→16。最後の1件は32 IDの代替形状による表示に限定。
- 利用枠　ユーザー申告残72%。開始付近の14時20分30秒の共有使用表示27%、中間終了14時31分37秒55%（残45%）。TerraのUnity実行中の表示42%、終了報告49%、Lunaの評価実装開始32%・終了38%。並行作業、古い時刻の取得がありモデル別の消費率は欠測。5時間の連続運転と単独30分の比較は未実施。

# 2026-12-16　信頼性と情報構成

- 実装済み　独立受信器、字幕確認、13構成の比較、別担当の16例。旧64試行は再加算していない。
- 動作確認済み　Python 414/414（38.766秒）、Edge 2画面支援と模擬音声。Unity・Questは未実施。
- 性能評価済み　[同期パイプ](docs/pc-receiver.md) と [オフライン投影](docs/transfer-results.md) の限定測定。人への有効性実証は0件。
- [191項目](docs/masters-checklist.md) は84→89、[優先31項目](docs/priority-31.md) は19→21。[重点24件](TASKS.md) は15件にPC範囲の証拠あり。各一覧は重複する。
- 開始時の git status は追跡済み変更36、未追跡134。HEAD 68e66f5、ローカルの origin/main 76566e7 より5先行・14遅れ。リモート更新、履歴操作、ステージ、プッシュなし。

## 共有枠の観測（日本時間）

14時09分50秒の使用表示11%から14時17分21秒の23%までを記録。並行実行とリセット予定値の揺れがあり、時間当たりの消費や個別モデル分は算出しない。Terraの開始値は欠測、終了報告14%。Lunaの再試行前後は16%表示。0%消費とは判定しない。

Astra担当は評価セット1組16例を作成。Terraは受信経路1件、初期試験1/1、Lunaは対象区別1件、初期試験3/3。両者とも自己報告の修正2回で、集計には文書や起動方法の調整が混在。統合後の受信3件・字幕4件・比較4件を含む全体試験とは区別する。単独30分の同等作業ではないので効率順位は付けない。

# 2026-12-16　PC開発の進捗

- Terra Medium が共通ビューと有限時刻検査を追加。観測を読む facts から推定値を除外した。[仕様](DESIGN.md)
- Luna Medium が音声認識無効時の話者別未完クリップ破棄、採点の真偽値と数値の区別、利用枠CLI、64試行の再実行を担当。
- 統合時にCLIの実測値を残量に反映する計算を修正。試行別の処理時間計測を追加し、部品別集計、ブラウザーでの双方向支援と音声を検証。[結果](RESULTS.md)
- python -X utf8 -B -m unittest discover -s Tools/tests で403件成功。PCのみ。今回はUnity側の変更、Unity試験、Quest 3実機試験、人の評価は実施していない。
- 今回は並行分担。5時間の逐次運転は未実施。5時間枠の使用表示は14時02分30秒に0%、14時07分25秒に8%（日本時間）。リセット予定時刻の値が異なり、モデルごとの消費率は算出しない。


## 2026-12-16 Long-session Scene Token work

- Added Tools/scene_token_history_sync.py and deterministic tests for bounded exact-order tails, checkpoints, delta gaps, duplicate/conflict handling, session isolation, and non-rewinding recovery.
- Executed 100/1,000/10,000/100,000-operation synthetic benchmarks. At 100,000, full-resend cumulative payload 663.66 GB; delta 21.30 MB; fixed-window resend 3.41 GB; checkpoint+delta 35.10 MB. Values are compact JSON only. Sender archive 13.30 MB, receiver checkpoint+tail 35.5 KB, maximum delta 217 B.
- New tests: 6/6. Not yet connected to production PC transport; no Unity runtime or real network verification.
- Details: docs/long-session-scene-token-v1-results.md and SceneTokenLogs/long-session-sync/latest.json. Added field lifecycle/status semantics to DESIGN.md.


## 2026-12-16 Common Scene Token view

- Added a provisional four-layer scene-token-integrated/1 view and adapters for scene-token-unity-observations/1, scene-token-collaboration/1, and pc-support/1.
- F2 order spine and speech context/summary map into history and situation layers. Absent complete event history/evidence root bodies remain tagged not_acquired.
- pc_receiver.py can write a canonical sidecar with --integrated-out without changing the input or legacy Unity output. Local checkpoint metadata can be applied and is session/tail/rewind checked, but is not wired into live sender/receiver transport.
- Initial run: 5 contract tests and 4 PC receiver tests passed. Draft 2020-12 validation was pending at that point; see the follow-up below.

Follow-up: the PC loop sends the integrated snapshot through localhost HTTP to a persistent independent receiver subprocess. That process sees only the integrated Token and returns a restored view, token-derived support facts, speech-target inference, and an evidence-bearing rule candidate. The parent keeps the legacy view for UI compatibility/equality checking, but sends only the child-derived fact to the support worker; missing-count questions do not fetch sender history. The layer-probe found a duplicated event/speech leak in `base`; the adapter now excludes those fields. In a single development case, D (through situation-dependent) reached specificity 2 while B/C abstained. Local Qwen3 4B repeated the utterance and was rejected by the output gate; the rule candidate remained available. Draft 2020-12 checks passed with jsonschema 4.26.0. Unity, separate-PC, Quest, and delta/checkpoint transport remain unverified.

Latest: added offline correlated detail request/response and extended the same one-case probe through E/F. A–F outcomes: A/D/E/F identify the target at level 2 with required evidence; B/C appropriately abstain. Sizes are A 2,830 B (legacy input), B 2,469 B, C 2,725 B, D 3,984 B, E total exchange 5,272 B (D token + 292 B request + 996 B response), F 5,907 B full-observation token. After correcting A's timing to include the same candidate generator, median processing over 40 repetitions is 0.0607/0.1054/0.1164/0.1597/0.1768/0.1958 ms for A–F; actual transport is excluded, and E excludes request/response I/O latency. E/F did not improve this scene over D. The fixture is still one author-created synthetic case, not independent evidence. Related tests: 39/39 pass.

## 2026-12-16 Twelve-scene scenario matrix

Created 12 author-authored synthetic cases and separate gold annotations in docs/fixtures/integrated-scene-scenarios-dev-v3. The cases cover pose, wrong selection, position/orientation error, order mismatch, repeated failures, stall, deictic speech, attention/operation conflict, unresolved candidates, scoped past-operation retrieval, and post-support result. Required layers intentionally vary: B answers 2 cases, C 5, D 10, E/F 11; all abstain on the one fundamentally ambiguous case. This is a structured rule-evaluator study, not an LLM, production support-loop, human, or independent evaluation.

Aggregate wire/content bytes A–F: 3,385/2,557; 17,566/1,166; 17,956/1,457; 18,642/2,174; 19,420/2,284; 19,109/2,557 B. A is a legacy-shaped projection, not the actual pc-support/1 serializer. E requests one operation event for gear-C at/before sequence 7 and returns only event S11/e6. D produces structured position/yaw corrections in S03/S04 (level 4 under the provisional scale). Rule-only median case time A–F: 0.0014/0.0005/0.0006/0.0014/0.0014/0.0014 ms; microbenchmark only, no I/O. Tests: 46/46 relevant tests passed; fixture/result JSON parsed. Full result and limits are in RESULTS.md and fixture README.
# 2026-12-16 research evaluation and retrieval update

- Development protocol: frozen; 9-file SHA-256 manifest verifies.
- New synthetic holdout: 60 items, 12 scenario types × 5; separate labels; author-created, not third-party/human independent evaluation.
- Frozen structured A–F evaluator: common F-answerable denominator 55; correct coverage A 55, B 10, C 25, D 50, E 55, F 55. All 5 fundamentally ambiguous items safely abstained in every condition. B's 60/60 overall correctness includes 45 information-limited abstentions and is not 60 resolved cases.
- Aggregate compact JSON payloads: A 20,594 B (legacy-shaped projection), B 87,830 B, C 91,237 B, D 95,376 B, E 99,322 B, F 98,485 B. E exceeds F by 837 B with five retrievals; this remains a synthetic payload count.
- Actual standalone receiver process: B–F x 60 all returned `needs_more_information` level 0. This is a documented mismatch between the generic scenario representation and runtime support interpreter, not a positive integration result.
- Scoped detail HTTP: implemented and verified between an independent subprocess and a loopback PC support server, with one matching event response and correlation checks. Not two-device transport; runtime support does not yet consume the fetched data.
- Tests: 25 targeted tests passed before documentation-only updates. Next: fix and test the runtime adapter/schema; integrate retrieved facts; test timeout/failure/reconnect; use actual pc-support serializer in baseline. Unity, real audio, two-device, Quest, and human benefit remain unverified.

Update: the 60-case final fixture is holdout-v3, generated from separately authored archetypes rather than copied development-case objects. Hashes are in its frozen-manifest.json. Final v3 bytes: A 20,649 B, B 87,880 B, C 91,287 B, D 95,456 B, E 99,402 B, F 98,565 B. One persisted HTTP demo: 435 B request + 421 B response, 27.77 ms single-run client RTT. The v2 metrics above are superseded pilot data.
# Current integration progress (2026-12-16)

- PC simulated learner/expert browser flow completed in one session through approved support, learner presentation, correct attachment, and support outcome in the integrated Token.
- Local Qwen3 invocation was attempted; repeated utterance rejected by validator. A grounded and clearly labeled rule fallback was approved. AI candidate quality remains unresolved.
- Support layer stores approval evidence and subsequent attachment observation without causal attribution.
- The previous support-layer pass completed with 500 tests; the later AI/Unity replay pass is recorded below.
- Unity runtime, human participant, real audio, Quest, and two-device communication remain unverified.

## 2026-12-16 — AI information-layer comparison and Unity replay bridge

- Added `Tools/compare_pc_ai_context_cases.py`; it projects the 12 existing development cases into AI-0…AI-5 inputs while excluding case IDs, scenario names, task queries, and gold labels. Projection/schema dry-run tests: 7/7.
- Executed local `qwen3:4b` once per case/condition (72 requests), retained raw inputs and outputs, then rescored without rerunning inference so spatial mismatch is not mislabeled as physical cause.
- Result: no condition achieved a fully correct target/problem/cause/action tuple on its design-answerable cases. AI-3 through AI-5 had zero unsupported target/problem assertions under the current post-hoc check, but action selection remained weak (2/10, 2/11, 2/11 correct respectively). AI-4 and AI-5 were identical projections because this fixture has no extra observations beyond the four layers.
- Replayed a saved 23-record `unity_pc_automation` capture through the existing Unity packet → integrated Token adapter. Final sequence 23/frame 5 validated as `scene-token-integrated/1` (26,902 B). This is saved PC automation replay, not a live Editor or Quest test.
- Existing recorded WAV/recognized-result SHA-256 matched. A fresh Windows ASR check was blocked by the current PowerShell execution policy; no policy change was made. New microphone capture/ASR remains unverified.
- Full Python suite: **511 passed**. Details and limits: `docs/ai-context-comparison-dev-v1.md`.

# Latest progress (2026-12-16): incremental projection and Unity bridge

- Added `Tools/incremental_observation_packet.py` based on the canonical Unity observation builder. The 1,000-update incremental output exactly matched full-history replay. Projection median 0.712 ms (reference baseline noted in prior report ~14.92 ms); end-to-end sender median 46.193 ms / p95 63.132 ms. This comparison is for the measured synthetic localhost path.
- 1/5/10/20 Hz short scheduled test processed all 8 updates per rate; latest RSS-corrected artifact is `docs/integrated-update-frequency-v2-20261216.json`.
- Added same-PC loopback Unity observation POST and approved-support poll path; C# code is not Unity-compiled or runtime-verified. Not Quest/LAN transport.
- Full Python suite: **519 passed**.
- 10k integrated HTTP run completed: 31,521,891 B body, capture median 199.222 ms / p95 384.681 ms, sender median 221.721 ms / p95 421.222 ms; final replay equivalence true. Sampled RSS peaked at 262,942,720 B.
- 1,000 update system communication including 1,001 `/state` polls: 12,302,579 B total; polls 9,251,332 B (~75.2%). This is a synthetic synchronous localhost scenario.
- Current limitations: F2/other capture operations still scan history and explain long-run cost; 10k per-1k time buckets, long-session semantic fidelity, network fault tests, Unity live test remain pending.


## 2026-12-17 F2増分処理の実装記録

- F2を追記イベントごとに更新する `Tools/incremental_f2_history.py` を追加。部品別操作数・grab数・失敗数、現在保持中の部品、直近操作/拒否、イベント連鎖ダイジェストを維持する。
- Scene Tokenのoperation_orderは部品ごとの直近256操作と明記し、全体順序を要する判定には使わない。完全連続履歴が確認できるときだけ累積件数を提示する。欠落後は件数を不明とし、古い詳細はアーカイブ取得に委ねる。
- 連続Trial更新で毎回全履歴再生とのF2一致を確認。ギャップ時のheld状態解除、全体順序の抑止、256件上限と300件累積カウントを検証。
- 1,000 pose更新のlocalhost合成HTTP試験はfull replayと一致。F2増分更新中央値0.025ms、p95 0.032ms。全履歴参照F2合成はsequence 1007で単発31.008ms。実ネットワーク/Unity/Quest測定ではない。
- 進捗率は据え置き: Scene Token 85%、通信 80%、初心者VR 55%、熟練者支援 65%、AI/音声/学習55%、全体68%。
- 残件: 長時間の操作イベント列専用試験、プロセス再起動/Checkpoint復元後の一致、他の全履歴走査の増分化、差分状態取得、実Unity/Quest/二端末検証。
- 詳細: `docs/f2-incrementalization-20261217.md`。テスト再実行結果は全体テスト完了後に追記する。
- 最終全体テスト: `python -B -m unittest discover -s Tools/tests -p "test_*.py"` が **524/524成功 (47.375秒)**。変更後に再実行済み。
- 1,000 pose更新localhost合成HTTP確認: full replayと一致、F2増分更新中央値0.025ms/p95 0.032ms、full-history F2参照(sequence 1007)単発31.008ms。Unity/Quest/実ネットワーク検証ではない。

## 2026-12-17 Checkpoint・差分状態・イベント通信の統合

- F2リデューサーにJSON checkpoint save/restoreを追加。10,000操作イベント（grab 5,000 / release 5,000）を処理した状態をJSONから復元し、次のイベント後の件数・順序が連続実行と一致することを確認。履歴欠落フラグとdigestも復元する。
- 部品ごとの操作尾部は標準256件。`Session(..., f2_order_tail=N)` および `--f2-order-tail N` で変更可能。チェックポイントにも上限を保存。必要メモリは概ね部品数×上限に比例する。
- 熟練者state endpointに `scene-token-expert-view-delta/1` を追加。既知versionは差分、同versionは本体省略、未知/期限切れversionは全view再同期。version cacheは直近128件。ブラウザは差分適用とbase不一致時のsnapshot再要求を行う。
- 1,000 pose更新のlocalhost測定では、熟練者state pollはsnapshot 1件＋delta 1,000件。poll本文6,062,731 B、送信updateとpollの合計9,478,251 B。操作イベント/Unity実機やWANの測定ではない。
- Unity bridgeはposeのみを既定50ms間隔・最大64行単位で送信し、pose以外の重要イベントは即時flush対象とする。列順と連番を保ち、切断時にqueueから捨てない。Python receiverは1..128件のbatchを順次適用し、同一行の再送は冪等、同一sequenceの異なる内容は拒否する。
- Nodeによるブラウザinline JavaScript syntax check成功。Python全体テスト **530/530成功 (47.926秒)**。
- 進捗の暫定更新: Scene Token 90%、通信・リアルタイム性82%、初心者VR55%、熟練者支援65%、AI/音声/学習55%、開発全体69.4%（5項目の単純平均）。
- Unity Editor compile/PlayModeは未実施。Unity CLI未導入・Editorプロセス不在のため、Unity bridge C#のEditor検証、Quest、別端末は手動実行待ち。F2 reducer checkpoint復元は確認済みだが、Session全体のプロセス再起動・ライブUnity再接続は未確認。
- 次: capture内の他の全履歴走査を減らし、Unity Editorでbatch送信と支援往復を確認。checkpoint/resumeと差分受信に通信切断を注入する統合確認も残る。
- 詳細: `docs/system-integration-20261217.md`; 差分状態の計測値: `SceneTokenLogs/f2-incremental-20261217/benchmark-1000-diff-state-final.json`。


## Latest system integration status (2026-12-17)

See [system integration status](docs/system-integration-status-20261217.md) for the completed session restart/checkpoint recovery, current Scene Token and Unity transport contents, 537-test result, provisional progress, and remaining Editor/Quest/two-device checks.

## 2026-12-17: DAG observation semantics and receiver bridge

The earlier cascade detach was removed. Only the selected part gets a detach observation; downstream attachments remain observed while prerequisite-dependent phase validity is marked invalidated. Archive restore preserves this distinction. Reattaching prerequisites revalidates extant physical attachments without inventing operations.

The PC source now computes assembly_progress; the integrated token carries observed process states and derived DAG state separately in the base layer. Expert display and Unity JSON map the same versioned definition reference and progress. A receiver-only test confirms the DAG fields are recoverable from scene-token-integrated/1 without reading pc-support history. Multiple recent rejection observations are retained; the current event is primary for expert review.

See docs/scene-token-assembly-state-semantics-20261217.md and docs/assembly-dag-workflow-integration-20261217.md. Unity Editor/Quest are unavailable; C# DTO is statically updated but not compiled/run in Unity. Latest full-suite status is being refreshed.

Verification update: python -B -m unittest discover -s Tools/tests completed **580/580 passing** in 58.197 s after the physical/logical state fix, integrated-token mapping, Unity DTO mapping, concurrent rejection ordering, and matching regression updates. git diff --check and Python py_compile passed. Unity is not installed/on PATH and the workspace has no C# project or Unity assemblies, so Unity compilation/PlayMode remains unverified.

Current five-area estimate stays **83.8%** for now: this change closes a reliability contract and adds PC receiver coverage, but tasks 4–6 still have incomplete Unity runtime and support interaction work. Do not count the C# DTO as runtime-complete.

Additional static Unity integration review: PcReceiverView previously rejected any incoming Session ID change and the HTTP bridge ignored a new Session if its sequence restarted below the old sequence. It now clears the displayed object set on an active Session change, accepts the new snapshot sequence, exposes SessionId/assembly progress, and rejects snapshots from retired Session IDs. A Unity EditMode regression was added for session switch and stale-session replay. It was not run: Unity Editor is unavailable and this workspace contains no .csproj or UnityEngine assemblies. Python regression remains 580/580; C# remains static-only.

## Current restart pointer (2026-12-17)

Use docs/RESUME-CURRENT-20261217.md as the canonical checkpoint. It supersedes the earlier physical-cascade description and records the current 580/580 Python result, exact PC example, unverified Unity boundary, provisional progress, and ordered next tasks. Current progress remains 83.8% (98/95/66/81/79). Existing worktree changes are intentionally preserved.
