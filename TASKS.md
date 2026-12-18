# Current next actions ? 2026-12-19

Use [RESUME.md](RESUME.md) and the [latest progress report](docs/progress-20261219-latest.md) as the source of truth. Preserve existing uncommitted changes.

1. Continue PC-executable unfinished work without retrying the unavailable Unity Editor.
2. Keep the following checks pending until their environments are available: arbitrary-axis Unity execution; remote/LAN network-path measurement; Unity JsonUtility/EditMode/PlayMode and Quest validation.
3. Keep overall estimate at 90.5% until evidence supports a change. Do not merge the 221-item development register with the research checklist or evidence ledger.
4. Final research evaluation, large comparison studies, and paper writing remain on hold.

---

# 再開時の最新タスクは [RESUME.md](RESUME.md) と、このファイル末尾の「incremental projection and Unity bridge」節を参照。古い時系列タスクは履歴として保持。

# Latest priority update (2026-12-17): runtime stability and Scene Token contract

- [x] Trace the candidate wait timeout: stale synchronous Qwen inference blocked a newer learner question on the single analysis worker.
- [x] Cancel the older inference when a newer Token arrives; close its Ollama HTTP connection.
- [x] Cancel current inference and join the analysis worker during Session shutdown; reject late results for closed sessions.
- [x] Add regression for newer observation cancellation and clean worker stop.
- [x] Verify cancellation, active-inference shutdown, and HTTP connection close; run full Python suite: 521/521 passed (50.085 s).
- [ ] Freeze the integrated Scene Token information fields, acquisition statuses, retention/checkpoint bounds, and on-demand retrieval contract against `docs/scene-token-information-contract.md` and `docs/fixtures/scene-token-integrated-v1.schema.json`.
- [ ] Incrementalize F2/history composition while comparing every resulting state with full-history replay.
- [ ] Delta-encode expert `/state` updates and measure total update + poll body bytes under identical conditions.
- [ ] Implement/test event-aware coalescing, then Unity loopback bidirectional runtime, expert 3D restoration, real ASR, multi-device/Quest.
- [ ] Keep the system estimate at 68% until a defined completion condition is newly met; research-scale comparisons remain deferred.

# Latest priority update (2026-12-16): AI and voice

- [x] Replace free-form Qwen candidate generation with constrained interpretation fields and validated Japanese rendering.
- [x] Run the integrated browser story with local structured AI, expert approval, learner hint, correct attachment, and support outcome Token.
- [x] Add a reproducible single-scenario AI-0…AI-5 context probe and preserve all raw outputs.
- [x] Route finalized ASR transcript events into the integrated Token with role/source/audio metadata; distinguish learner from coach speech.
- [x] Keep expert direct text-send and PCM duplex available; run their regressions.
- [x] Run full Python suite: 504 passed.
- [ ] Run microphone capture and local Windows ASR end-to-end with consented test speech; measure recognition confidence/latency if exposed.
- [ ] Expand AI context evaluation to distinct development and held-out cases; current single-case probe is not generalizable.
- [ ] Verify expert voice instruction semantics separately from approved direct instruction; real audio and two-device transport remain unverified.
- [ ] Validate structured AI outputs against mismatched/stale evidence and broader task scenarios.

# Current priority update (2026-12-16)

## Latest PC real-time integration pass

- [x] Project expert browser state from the integrated Token and show held/gap/freshness state.
- [x] Exercise 255/256/257 routing and checkpoint tails.
- [x] Recover a rejected/missing Delta base by current Checkpoint.
- [x] Compare periodic, event, and hybrid publishing against existing saved replay captures.
- [x] Run existing 100k synthetic long-session payload benchmark and preserve scope caveats.
- [x] Run full Python suite: 499 passed.
- [ ] Exercise sustained 1k/10k/100k updates through the integrated-token PC loop and measure RSS plus state/history/speech/support fidelity.
- [ ] Verify actual independent-process disconnect/reconnect, Unity runtime, two PCs, Quest, local AI, and real speech.

## Latest integration pass

- [x] Separate current-state/history/workflow/issue understanding from support decision and candidate output.
- [x] Prevent old failure summaries without a current trigger from reissuing a support candidate.
- [x] Make detailed operation counts conditional on matching filter and complete sequence coverage; partial archives abstain.
- [x] Connect initial integrated snapshot, later integrated delta, and checkpoint route to the PC workbench HTTP loop.
- [x] Re-run existing 60-case projections and structured adapter, recording candidate generation separately from scored answers.
- [x] Run full test suite: 496 passed.
- [ ] Stress the actual 256-sequence checkpoint boundary; test lost delta, reconnection, and automatic snapshot resynchronization.
- [ ] Connect workflow dependency facts and generic past-operation/failure-history details to live UI and approved support cycle.
- [ ] Verify coordinate frame and required-pose producer contract; test Unity runtime, two PCs, Quest, real audio, and human support effect.

- [x] Share a label-blind interpretation core between the standalone receiver and the structured regression adapter.
- [x] Re-run the existing 60-case synthetic set through the shared core; keep gold labels outside the interpreter.
- [x] Connect missing count information to scoped HTTP retrieval, Token enrichment, re-interpretation and an expert-approved support hint.
- [x] Preserve safe abstention on detail timeout; prevent stale rejection candidates from re-triggering after unrelated movement; retain measured 10+ second stall support.
- [x] Re-run full test suite: 489/489 passed.
- [ ] Extend runtime interpretation to the remaining general task families, beginning with past operations and repeated failures.
- [ ] Connect detail retrieval for those generic queries; verify restart/reconnect and out-of-order responses.
- [ ] Verify the actual producer contract for spatial requirement fields/coordinate frame.
- [ ] After runtime behavior is stable, freeze code/scoring and author genuinely new evaluation cases. Do not grow the evaluation corpus before integration.
- [ ] Unity, two-PC, Quest, real speech and human support evaluation.

# 2026-12-16　重点24件

PC模擬の範囲で確認した項目に印を付ける。下段は以前の優先順。実機や有効性の証明は含まない。

## 追加研究タスク　発話対象の情報構成

- [x] S1〜S6を固定したPC合成比較（20例）。詳細は[比較結果](docs/speech-context-comparison-v2-results.md)。
- [x] イベントID、対象ID、イベント種別の整合検査。
- [x] S5の誤対象・誤棄権を修正。旧20例は開発用データへ移行。
- [x] F2順序スパインと発話要約をPC受信経路・Unity DTOに統合（Editor runtime未確認）。
- [x] root参照/自己完結/cacheのローカルpayload比較、欠損・順序逆転・stale/expiry故障注入。
- [ ] root cacheの別プロセス実通信で総bytes/RTT/reconnectを測る。
- [ ] 長時間spineのcheckpoint/部分履歴取得を実装し、order query recallとbytesを比較。
- [ ] S5要約の通信量を縮小し、独立した新規データで再評価。
- [ ] ローカルQwenと規則ベースを同一発話・同一Scene Tokenで比較し、根拠の捏造も採点。
- [ ] 実際の音声認識結果と操作イベントを結ぶPCループ統合評価。
- [ ] 既存Unity Editorライセンス復旧後に6000.0.58f2で受信ビューを実行確認。

## A　統合
- [x] 独立プロセス間での状態復元
- [x] 全部品の動的3D復元（保存した32 IDの代替形状・2時点。全実メッシュと全接続は未完）
- [x] 作業者と熟練者の支援経路再確認
- [x] 2部品の視覚・音声・空間音声を確認

## B　情報構成
- [x] 順序・操作時刻・間隔の比較
- [x] 位置・回転・速度の比較
- [ ] 目的別の必要情報を別課題でも確定（途中操作の反例4組を確認。未知の実作業は未評価）
- [x] 常時保持と必要時取得の本文比較
- [x] 旧試行から独立した模擬設問と正解を作成

## C　イベント通信
- [x] PCのイベント別取得項目を定義
- [x] 欠落後に次の完全状態で再同期
- [x] 順序逆転と重複を拒否
- [x] 高頻度の連続100更新を照合
- [ ] 同一経路で通信量・遅延・復元精度を方式別比較

## D　支援・学習
- [ ] 発話・空間・操作の統合理解を改善
- [x] 字幕の誤認対象を確認して修正
- [x] 規則とローカルLLMの対象選択比較
- [ ] 学習用の正解ラベルを独立確定
- [ ] 誤操作と停滞の予測改善
- [ ] 先読み精度と実先行時間の評価

## E　管理
- [ ] モデル別の30分消費率を実測
- [ ] 同等の課題で開発効率を比較
- [x] 191項目と優先31項目を更新
- [x] Git履歴の分岐と未コミット状態を点検

---

# 優先順と完了条件

|順|対象|現在地と次の判定|
|---|---|---|
|1|共通インターフェース|PC版 v1 を定義。次は別プロセスでも試行・時計・座標系・版の不一致を拒否できるか試す|
|2|初心者・熟練者・AI|同一PCで承認と直接指示を確認。独立課題で保留と誤提案を測る|
|3|リアルタイム3D復元|2部品の値を照合済み。原点変換と画面表示の誤差を測る|
|4|観測と推定|観測側の許可項目を固定。推定の混入・旧版の再利用を継続試験する|
|5|イベント駆動通信|変更通知と履歴取得あり。切断、欠落、順序逆転で再同期を検証する|
|6|構成比較|64試行を再現。未使用課題で順序や時刻を問う質問を加え、部品別要約の限界を測る|
|7|通信量・処理時間・保持率|同じ質問頻度で常時保持と追加取得を比較し、要求と応答も含める|
|8|先読み・音声|予測の適用率と正答を併記。対象語の誤認時は確認を挟み、対象を自動確定しない|

Quest 3 が使えるまではPC観測で進める。実機が使える時点で [実機手順](docs/quest3-validation-phase.md) に沿って通常操作と独立注釈を優先する。
\n## 2026-12-16 addendum: speech evidence and unified Scene Token\n\n- [x] Analyze S5 wrong-target/abstention errors; add fail-closed handling for ambiguous target conflicts. Reused 20 cases are development data, not independent evaluation.\n- [x] Integrate F2 order spine and speech-context summary into the PC receiver path. Unity DTO changed; Editor runtime remains unverified.\n- [x] Compare local payload/fault behavior for reference-only, self-contained, and receiver-cache evidence modes.\n- [x] Measure synthetic size/serialization stress for long order spines.\n- [ ] Consolidate speech_context/speech_summary duplication compatibly, then create new evaluation data.\n- [ ] Measure sync bytes, RTT, and reconnect using a separate-process evidence cache.\n- [ ] Implement/evaluate checkpoints or per-part spine summaries for long sessions; compare order-query recall and bytes.\n- [ ] Freeze rules/scoring, then evaluate a new independent speech-target holdout, including appropriate abstention.\n- [ ] Compare local Qwen and rules on identical input, Scene Token, and data.\n- [ ] After Unity Editor license recovery, run receiver/3D restoration in 6000.0.58f2.\n

## Long-session Scene Token follow-up

- [x] Specify the four information layers and tagged missing-data states in DESIGN.md.
- [x] Add a bounded receiver prototype for ordered deltas, checkpoint recovery, and old-history unavailability.
- [x] Run synthetic transport-volume comparison at 100, 1,000, 10,000, and 100,000 operations; save results.
- [ ] Repeat size comparison using the exact legacy F2 target_order wire representation, including delta and checkpoint encodings.
- [ ] Integrate deltas/checkpoints with independent PC sender/receiver processes and inject packet loss, duplicates, reorder, disconnect, and last-delta loss.
- [ ] Measure order-query recall for recent tail versus sender archive retrieval; tune the provisional 256-event window.
- [ ] Re-run root-mode comparison after fixing schema and scoring, on new independent data and real work logs if available.
- [ ] Verify Unity DTO and 3D restoration in Unity 6000.0.58f2 after license recovery; until then keep it marked unverified.


## Integrated Scene Token v1 candidate status

- [x] Define a four-layer common contract while retaining existing source schemas.
- [x] Add adapters for Unity observation packets, collaboration/1, and pc-support/1.
- [x] Add tagged states for observed/not_acquired/not_applicable/unknown/retrieval_failed.
- [x] Add optional PC receiver sidecar output and local checkpoint application checks.
- [x] Validate the JSON Schema with a Draft 2020-12 validator in the project test environment.
- [x] Reject missing required fields, wrong field types/statuses, unsupported schema IDs, and unknown fields under Draft 2020-12 validation.
- [x] Send integrated snapshots through the PC loopback HTTP route and expose the receiver-restored view.
- [x] Derive support facts from an independent receiver process that receives only integrated Token JSON; keep legacy form only for display/compatibility and equality checks.
- [x] Run a same-case development comparison of legacy-shaped A against integrated B/C/D with a shared deterministic candidate generator.
- [x] Add identity-correlated offline detail request/response and extend the same development case through E/F; this is not live transport.
- [x] Create 12 author-created development cases across base/history/situation/detail and a fundamentally ambiguous case; retain gold separately.
- [x] Run A–F across those 12 cases with separate measures for information-limited and fundamentally appropriate abstention.
- [x] Include scoped E retrieval by event type, part, sequence bound, and requested fields; only one matching event is returned in S11.
- [ ] Create a new evaluation set after the rules and scoring are frozen; third-party annotation remains unperformed.
- [ ] Connect detail request/response to the independent PC receiver over HTTP; test failure, timeout, stale response, reconnect, and total response latency.
- [ ] Add held-out cases and report target accuracy, support specificity, false assertions, abstentions, token bytes, and processing time.
- [ ] Improve or retain the local Qwen output gate based on a broader, frozen evaluation; one echo case is not enough to characterize Qwen.
- [ ] Add legacy F2-equivalent wire encoding and compare against the 350,263 B / 10k baseline.
- [ ] Connect actual delta/checkpoint delivery to independent sender/receiver processes.
- [ ] Extend Unity receiver DTO and runtime tests for the integrated schema after Editor access is available.
- [ ] Verify speech/evidence resolution, 3D restoration, and support approval end-to-end with a new independent work log.
# 2026-12-16: frozen protocol, holdout, and runtime gap

- [x] Freeze the 12-case development evaluator/scoring/schema/labels with SHA-256 manifest.
- [x] Create a separate 60-case, author-created synthetic dataset after the freeze; store gold separately and record its hashes.
- [x] Run frozen A–F scoring and separate correct answers from appropriate information-limited and fundamental abstentions.
- [x] Run the production standalone integrated receiver process on B–F holdout projections and save its actual output.
- [x] Add a loopback HTTP endpoint for token-bound, scoped detail retrieval and test it from a separate receiver-side Python process.
- [ ] Adapt the runtime receiver to the structured task/relationship fields without mixing observations, requirements, and inference; rerun the same support scenarios after fixing a runtime adapter specification.
- [ ] Add HTTP timeout, retrieval failure, replay protection at the endpoint, reconnect, and stale-response tests.
- [ ] Route received detail responses into runtime interpretation and validate support-candidate evidence/approval handling.
- [ ] Replace generic condition A with actual production `pc-support/1` serialization in a paired runtime evaluation; keep wire-size comparisons separate from information-content comparisons.
- [ ] Freeze a new version before any rule changes; do not reuse the v2 results as independent evidence after tuning.
# Current system integration tasks (2026-12-16)

- [x] Run one same-session PC simulation through learner action, integrated-token receive, support candidate, expert approval, learner hint, and correct attachment.
- [x] Record local model output and validator rejection; distinguish AI output from rule fallback.
- [x] Carry approved support evidence and subsequent observed attachment outcome in the integrated Token support layer.
- [x] Show candidate origin and evidence IDs to the expert before approval.
- [ ] Fix AI candidate generation so it adds useful, grounded content rather than echoing the utterance; keep safe fallback.
- [x] Run/re-record full suite after these changes: 500 passed.
- [ ] Test out-of-date candidate rejection, modified/declined support, and a post-approval non-attachment outcome in browser integration.
- [ ] Verify real audio, Unity runtime, Quest, two-device networking, and human support effect when available.

## AI context and Unity handoff update (2026-12-16)

- [x] Build the AI-0…AI-5 runner over the existing 12 development cases without leaking labels, task query, case ID, or scene family to the model.
- [x] Execute 72 local Qwen requests and save raw inputs/outputs; rescore separately with mismatch-versus-cause semantics corrected.
- [x] Verify the existing Unity capture packet adapter by replaying a saved PC automation log into a validated integrated Token.
- [x] Run full Python test suite: 511 passed.
- [ ] Improve and relabel AI action selection before any model-generated action can be used; current benchmark has no exact four-field match.
- [ ] Run fresh local ASR using an allowed execution path after resolving the PowerShell policy block without weakening system security.
- [ ] Connect a live Unity Editor/runtime and verify Unity → integrated Token on the project version 6000.0.58f2; current check was replay-only.
- [ ] Verify Quest, real-time microphone/ASR, two-device transport, and human support outcomes separately.

# Latest priority update (2026-12-16): incremental projection and Unity bridge

- [x] Add incremental observation packet reducer while retaining full-history reference.
- [x] Compare every intermediate packet against full replay on mixed 120-observation test fixture.
- [x] Run 1,000 integrated HTTP updates; final projection matched full replay.
- [x] Measure scheduled localhost sends at 1/5/10/20 Hz, 8 each; preserve RSS and limits.
- [x] Add Unity Recorder observation callback, Python observation/poll endpoints, and same-PC C# HTTP bridge.
- [x] Run complete Python suite: 519 passed.
- [x] Finish 10,000 integrated update benchmark, verify output + external RSS sample + full replay equivalence.
- [x] Rerun 1,000 updates with browser `/state` poll body included in system total.
- [ ] Confirm Unity Editor compilation and same-PC Unity↔Python live exchange when licensed Editor is available.
- [ ] Complete long-session history/interpretation incrementality; F2 and several capture paths still use full history.
- [ ] Add 1k-block timing buckets to long run and test long-session history/speech/support fidelity and network fault recovery.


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
