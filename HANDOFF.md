# Latest handoff ? 2026-12-19

Start with [RESUME.md](RESUME.md). Current status and evidence: [progress report](docs/progress-20261219-latest.md), [visual chart](docs/progress-20261219-latest.svg), [register audit](docs/master-register-audit-20261219.json), [C# smoke](docs/unity-csharp-static-smoke-20261219.json), and [TLS loopback measurement](docs/loopback-tls-transport-20261219-r100-reuse-final-v3.json).

Verified: Python 632/632; standalone Unity-facing C# compile; receiver stub harness 5/5; local Ollama synthetic PC smoke for drone and panel-kit. Unity Editor/Quest and remote LAN are not validated. Project estimate remains 90.5%.

---

## 2026-12-17　PC支援とUnity形式の結合確認

[4層の契約・根拠・測定・残課題](docs/pc-guidance-continuity-20261217.md)。誤部品・誤取付先と模擬姿勢差の案内、逐次予測、履歴照合、Unity形式への発話挿入と再開を確認。実Whisper・Ollama、Edge 2画面、HTTP 1,200更新。Python 559/559（55.258秒）。C# 47ファイルは単体コンパイル成功。暫定96/95/65/79/78、均等平均82.6%。長時間のメモリ、Unity PlayMode、実マイク、Quest、実LANは未確認。研究評価は保留。

# 再開時はまず [RESUME.md](RESUME.md) を読むこと。最新の実験・実装状態は同ファイルと `docs/incremental-unity-transport-20261216.md` にまとめた。以下は時系列の過去hand-off記録。

# Latest handoff: AI and speech integration (2026-12-16)

Read `docs/ai-support-audio-integration-20261216.md`. The PC browser flow was rerun with actual local Qwen3 structured interpretation: `magnetic-leg / attachment_rejected / unknown cause / position_or_orientation missing / clarify`. Candidate text is rendered only after validation; the expert can approve, edit, reject, or directly send text. The browser demonstration completed approval → learner hint → correct attachment → next integrated Token records the result without asserting causal effect.

The AI-0…AI-5 one-scenario probe and raw output are in `docs/pc-ai-context-probe-20261216.json`; it is development-only, n=1 per condition. The local Windows ASR route now inserts finalized learner/coach speech into the integrated Token, with role/source/hash/duration; tests use a mocked recognizer. Physical mic and Windows ASR were not exercised. Direct expert text and PCM duplex regression tests pass. Full suite: 504 passed.

New source: `Tools/compare_pc_ai_context.py`; transcript bridge: `Tools/pc_voice.py` → `Session.commit_asr_transcript` in `Tools/pc_support_loop.py`. Next: consented real mic/ASR run, robust held-out AI context cases, stale/mismatched evidence checks, then two-device voice + Token transport. Keep Unity/Quest and human support efficacy marked unverified.

## Latest handoff: PC real-time integration pass (2026-12-16)

Read `docs/realtime-integration-pass-20261216.md`. The integrated-token PC loop now returns an expert display projection derived from the received `scene-token-integrated/1`; the expert browser canvas uses that projection, including held state and observation-gap/freshness indicators. A failed Delta request falls back to a current Checkpoint. Tests verify 255/256/257 boundary selection and injected base-loss recovery. Full Python suite: 499 passed.

Periodic/event/hybrid replay comparison was extended and run against existing drone and panel captures. This replay transport is a separate schema from the integrated-token PC loop. The 100k long-session values likewise reuse the deterministic JSON benchmark and are not integrated route/network measurements. Next focus: replay/load the actual integrated PC route at 1k–100k events with RSS and state/history/speech/support fidelity checks; then explicit disconnect/reconnect and stale support invalidation. Unity runtime, Quest, two-device link, local AI and real speech remain unverified.

## Latest handoff: shared runtime interpreter (2026-12-16)

Latest follow-up: read `docs/system-integration-regression-20261216.md` and artifacts `operational-receiver-regression-7.json`, `shared-interpreter-regression-7.json`, and `detail-support-loop-count-demo-6.json`. Shared interpreter now separates `understanding`, `derived`, `support_decision` and `support_candidate`. It requires scoped complete event coverage before answering total operation counts. PC loop now sends snapshot → integrated delta and accepts checkpoint recovery; tests cover delta application, stale base rejection, checkpoint endpoint, and idempotent same-state re-send. Full tests: 496 passed. Do not call candidate counts accuracy. The 256-sequence boundary, delta loss/reconnect/resync, Unity, two-PC, Quest and real speech remain unverified. This latest note supersedes older counts and artifact names below.

Start with `docs/runtime-interpreter-integration-20261216.md`. Shared core: `Tools/scene_token_interpreter.py`; runtime subprocess: `Tools/scene_token_integrated_receiver.py`; PC HTTP route and detail application: `Tools/pc_support_loop.py`. Repro commands: `python -X utf8 Tools/evaluate_shared_interpreter_regression.py` and `python -X utf8 Tools/compare_operational_receiver_v2.py` (run outputs are immutable regression artifacts; output filenames are `*-regression-3.json`). Detail + approval demo: `python -X utf8 Tools/run_integrated_count_support_demo.py` (artifact `detail-support-loop-count-demo-4.json`). Tests: `python -X utf8 -m unittest discover -s Tools/tests` → 490 passed.

The old 300/300 information-limited baseline is superseded by 10/60 rule candidates for D/E-before-retrieval/F, specifically pose mismatch cases; this is candidate availability, not overall correctness. The structured query adapter returns the previous coverage but remains a separate task projection over shared extracted facts. Next: extend generic runtime facts for past operations/repeated failures/target conflicts without case IDs; implement live detail retrieval for those queries and test reconnect/reordered response; keep actual Unity/two-PC/Quest/human validation marked incomplete.

## 2026-12-16　F2 + 発話要約・根拠保持の引き継ぎ

最新の[根拠保持結果](docs/speech-evidence-retention-v1-results.md)。S5既知2不一致（明示訂正文の棄権、把持/拒否競合の誤選択）に一般規則を実装し、既存20開発例は20/20になった。同fixtureは既に修正に使ったため、新たな正当性根拠として再利用しない。

PC captureはF2 schema `/2` の `target_order` + `speech_summary` を生成。summaryには観測時系列から得たcurrent target、held event IDs、一意なrecent rejection根拠またはambiguityフラグが入る。受信JSONも `/2` へ上げ、Unity DTOに伝搬。Python統合テストは成功。Unity C#のEditor実行はライセンスがないため未確認。

根拠方式の模擬比較は参照11,577 B、自己完結12,225 B、cache+digest12,306 B/20組成Token。root tableを一度同期すると740 B。cache coldはroot9件について9往復、取得成功なら20/20維持、失敗・期限切れなら対象を棄権し11/20。header/実ネットワークは未測定。順序spineは合成10,000操作で350 KB、直列化median1.96 ms。現在の全保持は長時間に非効率。

次の作業: 1) S5の訂正文/明示現在・曖昧指示語規則を別の未見合成セットまたは独立ラベルログで評価。2) root cacheの別プロセス通信と追加要求/応答を測定。3) event table再同期、欠落、順序逆転、session切替、再接続を実プロセス間で評価。4) operation spine checkpoint/範囲保存の保持対recallを比較。5) 同一fixtureでローカルQwenを比較。Unity 6000.0.58f2指定を維持し、ライセンス復旧は人の対応事項。

## 2026-12-16　発話対象Scene Token構成比較の引き継ぎ

最新結果は[発話対象S1〜S6比較 v2](docs/speech-context-comparison-v2-results.md)。固定済み6方式を新規作者作成合成20例で比較した。S5要約は完全一致18/20、対象precision/recall 91.7%/91.7%、誤対象1。平均JSON 256 BでS1より111 B大きく、最小構成ではない。S6詳細履歴は16/20・recall83.3%・誤対象3・312 B。外部イベント台帳がないとIDだけを根拠にするS5は10件棄権し、完全一致50%。

試作v1/v2はS2/S4が規定入力とずれていたため探索結果として保存し正式比較から除外。S2は現在操作対象ID、S3は直前イベント、S4は把持中対象＋取付拒否イベントとして定義し直した。比較fixture v3実行前にevent ID、part ID、grab/reject event typeの整合検査が通っている。

次は、S5の誤対象1件とS6の誤対象3件を確認しつつ、v3を見てルール調整した場合はv3を開発データへ移す。対象語彙と状況規則を再固定して新しい評価データを作る。次に同一fixture・同一出力schemaでローカルQwenと規則ベースを比較し、AIの観測外情報生成も採点する。その後、支援候補内容・根拠の妥当性と発話認識経路への適用を評価する。

Unityプロジェクト指定版は6000.0.58f2。Editorライセンス復旧は人の対応待ち。PC研究を継続し、Unity/Quest実行確認とは混同しない。

## 2026-12-16　発話対象のF2コンテキストとUnity版確認

次の研究入口は [F2発話対象パイロット](docs/f2-speech-target-context-v1.md)。F2の観測文脈に把持中の部品と直近の拒否イベントを加え、指示語付き取付不具合発話のみを根拠付きで解決するルールを実装した。発話ID・根拠イベントIDはAI支援候補にも残る。人の承認は維持する。

合成14例の内部パイロットv2: 明示対象のみ9/14、文脈ルール14/14、誤選択0、推定根拠ID5/5、Token JSON 24,212→27,126 B (+2,914 B, +12.04%)。関数中央値1.4 µs/p95 2.0 µs。別部品への複数拒否は保留。作者作成の合成結果であり、人・独立評価ではなく、AI/支援効果の比較でもない。旧12例はv1開発結果として維持。

Unity版確認: `ProjectSettings/ProjectVersion.txt` は `6000.0.58f2`。同版と過去に使われた `2022.3.62f3` はHub Editor配下にどちらも存在し、他に `6000.4.3f1` もある。Unity 6000.0.58f2のスクリプトbuild/domain reloadは成功したが、EditMode開始前に有効Editorライセンスがないとしてexit 198。ライセンス回避・Hubログイン・アカウント/ライセンス変更はしていない。次は許可済みアカウントでHub認証/ライセンス状態を人が確認し、プロジェクト指定版でEditModeとPlayModeを実行する。別版への切替やプロジェクトupgradeはしない。

## 2026-12-16　F2 / PC-Simulation to Unity receiver integration

Current F2 scope and PC/Unity bridge: [PC support integration](docs/pc-support-integration.md). `pc_support_loop.capture` now includes per-part target-order spines derived from observed operation records with event-ID evidence. With a Unity recorder folder configured, accepted snapshots are atomically projected to `receiver-unity.json`; `PcReceiverView` can follow the same recorder folder and retains the F2 spine alongside restored position/rotation/attachment state. `SceneTokenCaptureAdapter` binds a configured receiver view to its recorder. Support decisions/outcomes remain in the loop event journal and `support-latest.json` is cleared after recovery.

Verified in local synthetic PC Trial: wrong mount rejection → F2 composition and HTTP receipt → restored Unity snapshot → local deterministic support candidate → approval → correct mount → support clear and persistent decision/clear events. Python support-loop 9/9, receiver 3/3, F2 composition 7/7. No Unity Editor instance was connected. Headless Unity's C# script build and domain reload succeeded, but the run exited before tests because this machine has no valid Unity Editor license; do not report Unity test pass. Next: run the focused `PcReceiverView` EditMode test and `PcLoopLocalModelBrowserAndRecovery` PlayMode test in an already licensed Unity environment. Do not change license state. Quest and two-device networking remain untested.

## 2026-12-16　永続ランナーの追加

[ランナー仕様・制限](docs/research-runner.md)。`python Tools/research_runner.py --dry-run` で模擬遷移を確認。利用枠・モデル照会が失敗した場合は安全停止。明示タスクリスト3件を読み取り専用で進める最小構成。終了イベントに実モデル名がなければ要求値のみ記録する。Unityを含む任意TASKSの実装まで完全無人では行わない。

# 次回の入口　配置試験とUnity連携後

通常運用は GPT-6.3 Astra Medium 15% → GPT-6 Luna Medium 50% → Astra 25%。残り10%が予備枠。残量10〜20%はAstraの通常枠。Lunaは一問題で改善のない反復を避け、未解決理由を記録して別タスクへ移る。残り35%または実行可能タスク枯渇でAstraへ一括引継ぎ。残り10%で通常運転を終了。上限5時間。終えた工程の未使用枠は残量に戻して次工程へ繰り越す。使用率の自動取得が失敗したら明示した手入力残量を使い、未知の数値を補完しない。モデル別使用量は共有枠から推定せず、開始・終了値と作業量を記録する。

[結果](RESULTS.md) と [未解決](ISSUES.md) を読む。これまでの入力で調整した後の再実行は開発扱い。次の独立課題では発話・注目・操作対象の組合せを採点前に検査し、明示IDのない自然発話も含める。

1. 位置・姿勢の復元と接続関係の完全性を分け、32部品の複数取付先と欠測を保持する。
2. [独立受信](docs/pc-recovery.md) に切断検出と照合期限を加え、再接続待ちから表示まで測る。
3. 途中順序の照会確率を固定し、全量・要約・照会の期限内正答率と実通信量を比較する。

[Unity再現](docs/receiver-unity.md) ・ [配架と反例](docs/placement-results.md)。Gitの分岐とユーザーの未コミット変更を保持する。以前の「未実施」は該当試験の日付で読む。

## 2026-12-16　独立受信・卓上16例の後から再開

下の旧指示にある独立受信器と別作問は実施済み。[結果](docs/transfer-results.md) と [通信](docs/pc-receiver.md) を参照。次はPC支援画面につなぐ前に、最終更新欠落と再接続時の復旧を、状態一致と中間履歴の完全性に分けて比較する。予測では結果時刻を独立記録し、誤警報・見逃し・先行時間を比較する。今回の16例を再利用した調整は開発扱い。

利用枠は次の通常作業を同一枠内でモデルごとに単独計測し、実働時間、完了条件、初回と修正後のテスト、修正回数を残す。並行実行分を個別に割り振らない。予備10%を割る見込みなら30分に満たなくても打ち切って記録する。

# 次の担当へ　2026-12-16

[進捗](PROGRESS.md) と [課題](ISSUES.md) を確認し、[優先順](TASKS.md) から担当範囲だけ読む。過去の docs/RESUME.md の「未修正3件」は解消済み。未コミット変更を保持する。

次のTerra担当は [共通仕様](DESIGN.md) の受信検証を送信元と切り離す。試行・時計・座標系の混在、重複、順序逆転、欠落時の再同期をPCで試す。Luna担当は同一観測で故障注入と復元テストを実施する。

研究判断では [実験結果](RESULTS.md) の部品別要約を候補とする。順序の異なる同一集計の操作列を組にし、時刻と順序を問う設問を実装前に固定する。[研究目的](RESEARCH.md) に沿って、答えられない場合の保留も採点する。

## 利用枠

~~~powershell
python -B Tools/codex_usage_snapshot.py
python -X utf8 -B Tools/scene_quota.py
python -X utf8 -B Tools/scene_quota.py 20 24 --remaining 56 --elapsed 45 --csv SceneTokenLogs/quota.csv
~~~

最後は入力例。位置引数は先頭から完了した工程の消費率を最大4件、残量は現在の実表示、経過は分。未入力の消費率は仮推計で、進行中の工程は残り時間で按分する。残量省略時は満枠から経過分を引く。切替前後に時刻と残量を記録し、枠更新や並行作業をまたぐ差分は個別モデルの校正に使わない。CLIは切替の提案までを行う。


## Long-session Scene Token handoff (2026-12-16)

A four-layer proposal and tagged missing-state semantics were added to DESIGN.md. Prototype files: Tools/scene_token_history_sync.py, Tools/research_task_long_session.py, Tools/tests/test_scene_token_history_sync.py. Six unit tests pass. Synthetic compact-JSON results for 100/1k/10k/100k ops are in docs/long-session-scene-token-v1-results.md and SceneTokenLogs/long-session-sync/latest.json. At 100k: full resend cumulative 663.66 GB; delta 21.30 MB; 256-window resend 3.41 GB; checkpoint+delta 35.10 MB. Sender detail archive 13.30 MB; receiver checkpoint+tail 35.5 KB; max delta 217 B. No production transport, real link, Unity, or Quest verification. Root-mode comparison remains development-only 20 cases; see report. Next: compare exact legacy F2 wire format; connect delta/checkpoint to independent PC processes; test last-delta loss/reconnect; evaluate old-query recall and select window size; use new independent data after freezing schema.


## Integrated Scene Token v1 handoff (2026-12-16)

The PC loop sends scene-token-integrated/1 to a persistent independent receiver subprocess; the child receives only Token JSON. The adapter removes rolling events and speech state from base to prevent ablation leakage. Latest one-case development result: A/D/E/F recover the target and level-2 clarification with evidence; B/C appropriately abstain. E runs an offline identity-correlated detail request/response (not live retrieval); total 5,272 B. F embeds all fixture observations (5,907 B). Both equal D's decision and cost more, so detail was unnecessary for this case. Run 7 corrects a timing asymmetry; use its medians A–F 0.0607/0.1054/0.1164/0.1597/0.1768/0.1958 ms. They exclude transport; E excludes request/response I/O. A local Qwen3 4B call echoed the learner utterance and the output gate abstained; do not infer general model quality from one call. See RESULTS.md and run-7/report.json. Tests: 6 + 14 + 4 + 5 + 10 = 39 passed. Next: build/freeze 12 distinct scenarios and separate gold labels; add real detail retrieval to the receiver process with timeout/failure/reconnect tests; compare rule/AI/hybrid. Unity, Quest, two-PC, live retrieval, delta/checkpoint transport, and independent evaluation remain unverified.

Latest after that one-case probe: `Tools/integrated_scenario_matrix.py` generated/evaluated 12 synthetic development scenarios in `docs/fixtures/integrated-scene-scenarios-dev-v3/`. Gold labels are separate. B/C/D/E/F answer 2/5/10/11/11 declared-answerable cases; A legacy-shaped projection answers 11. All conditions abstain on S10, which is ambiguous even with full observations. No unsupported assertions or inappropriate abstentions in this authored set. Scoped E query on S11 returned only S11/e6 for gear-C attach at/before sequence 7; the later event was filtered. S03/S04 include structured position/yaw correction suggestions (level 4, provisional). A is not the production pc-support serializer; output bytes include large integrated envelope overhead. Rule timings are microbenchmark only. Related tests now 46/46; do not describe these data as held-out/generalization. Next: connect scoped detail protocol to actual independent receiver HTTP route; test timeout/failure/stale/reconnect. Freeze solver and scoring, then create distinct evaluation data. Qwen, Unity, real audio, two-device, Quest, human support effect remain unverified.
# Handoff: 2026-12-16 holdout and detail retrieval

The dev-v3 A–F evaluator, labels, schema, tests and prior result were frozen before generating a new data set. Verify `docs/fixtures/integrated-scene-scenarios-dev-v3/frozen-manifest.json`. The separate `integrated-scene-scenarios-holdout-v2` fixture has 60 synthetic cases (5 per each of 12 scene families), separate labels, results, actual standalone receiver output and its own hash manifest. It is author-created, not third-party or human evaluation. Holdout-v1 is a superseded pilot with a mislabeled near-aligned position negative control; do not cite it as final.

Frozen evaluator common-denominator correct answers among 55 F-answerable cases: A 55/55, B 10/55, C 25/55, D 50/55, E 55/55, F 55/55. Five fundamental ambiguities abstain correctly across all conditions. Payload sums are A 20,594 B (legacy projection), B 87,830 B, C 91,237 B, D 95,376 B, E 99,322 B, F 98,485 B; E has 5 request/response exchanges and is 837 B more than F. Synthetic compact JSON only.

Important negative integration result: the actual `scene_token_integrated_receiver.py` process returned `needs_more_information`, level 0, on all 300 B–F holdout inputs. Its runtime fact extractor does not yet consume the generic scenario fields. Do not present structured evaluator scores as production support performance.

Added `POST /detail-request` in `Tools/pc_support_loop.py` and a separate receiver-side HTTP client `Tools/scene_token_detail_http_client.py`. One real loopback exchange returned one matching `grab` event; stale identity rejection, duplicate apply idempotence and event logging pass. Retrieved detail is not yet routed into support interpretation. Remaining: timeout/failure/reconnect, replay/stale response handling, actual `pc-support/1` baseline, runtime adapter design, then evaluate revised runtime on a newly frozen set. Targeted test run was 25/25. Unity runtime, two machines, Quest, human support effect remain unverified.

Update (supersedes v2 figures above): final holdout is `integrated-scene-scenarios-holdout-v3`, with fresh archetypes authored independently of dev-case objects. Among 55 cases answerable from F: A/B/C/D/E/F correctly answer 55/10/25/50/55/55. Five fundamental-ambiguity cases are correctly abstained across all conditions. Total JSON bytes are 20,649 / 87,880 / 91,287 / 95,456 / 99,402 / 98,565 respectively; E is 837 B more than F. Still author-made synthetic, not third-party/human evaluation. The 300-row runtime receiver result remains all `needs_more_information`; its vocabulary mismatch is the main integration blocker.

## Latest AI and Unity replay handoff (2026-12-16)

The 12-case local AI-0…AI-5 comparison is recorded in `docs/ai-context-comparison-dev-v1.md`. It ran 72 `qwen3:4b` requests once each. Raw responses are in `docs/pc-ai-context-cases-dev-v1.json`; corrected post-hoc scores are in `docs/pc-ai-context-cases-dev-v1-scored.json`. No condition produced a fully correct four-field result. AI-3 had the correct target in 6/10 answerable cases and the correct action in 2/10. Do not ship model actions as instructions; preserve validation, expert approval and fallback.

The existing Unity packet adapter produced a valid integrated Token from a saved 23-record PC automation capture (26,902 B). It is replay evidence, not live Unity/Quest operation. A fresh ASR invocation was blocked by PowerShell execution policy and was not bypassed. Existing WAV/recognized-result hashes match. Python suite after this pass: **511 passed**.
## Latest handoff: reviewed PC collaboration demo (2026-12-16)

Read `docs/integrated-demo-20261216.md`. A full simulated browser session now connects grab/rotate/rejected mount, ambiguous learner utterance, separate receiver interpretation, local Qwen3 validation, grounded rule fallback, expert approval, learner hint, correct attachment, and support outcome carried in the next integrated Token. Qwen3 (`qwen3:4b`) repeated `これが入らない`; validation rejected it, and the grounded rule fallback was visibly marked. The next Token reported `attached_after_approval`, with causal effect explicitly `not_established`. This is simulation, not a human causal result. Full Python suite: **500 passed**.

# Latest handoff: incremental capture and Unity loopback bridge (2026-12-16)

Read `docs/incremental-unity-transport-20261216.md` first. The new `Tools/incremental_observation_packet.py` reducer applies contiguous unseen Unity observations through the existing `ObservationTokenBuilder`; full `produce()` remains the reference. On 1,000 synthetic PC updates, the canonical incremental projection matched full replay, projection median was 0.712 ms, and compact-ACK update body total was 3,051,247 B with 46.193 ms send median / 63.132 ms p95. Scheduled localhost tests processed 8/8 updates at each 1, 5, 10 and 20 Hz; short synthetic trials only, not sustained real-time evidence. Full Python suite: 519 passed.

**Long run completed:** 10,000 integrated updates finished in about 40 minutes. Artifact `docs/integrated-http-10000-update-incremental-20261216.json` verifies final equality against full-history replay. Total update HTTP body 31,521,891 B; send median 221.721 ms / p95 421.222 ms; F2 composition median 33.690 ms. External RSS sampler reported 1,219 samples, 96,788,480 B min and 262,942,720 B max. This run predates `/state` poll accounting and excludes browser polling.

Unity same-PC bridge code was added (`SceneTokenHttpBridge.cs`, Recorder event, `/unity-observation`, `/unity-support-poll`) and Python endpoint regressions passed. It binds to loopback and is not reachable from Quest or a second PC. Unity Editor/6000.0.58f2 compile/runtime remains unverified; do not remove lockfiles, bypass license, or change Unity version. The frequency benchmark's RSS fields require the latest v2 artifact after fixing Windows handle typing.

1,000 updates including an expert-browser `/state` poll after each update have now completed: `docs/integrated-http-1000-update-system-traffic-20261216.json`. Total body is 12,302,579 B (3,051,247 update route + 9,251,332 polls; poll responses make up ~75.2%). Frequency RSS-corrected artifact: `docs/integrated-update-frequency-v2-20261216.json`. Report and root progress files have been updated. The suite ran 519/519 before the final benchmark/report-only edits; the RSS script was separately rerun successfully.

## Prior handoff notes


## 2026-12-17: DAG observation semantics and receiver bridge

The earlier cascade detach was removed. Only the selected part gets a detach observation; downstream attachments remain observed while prerequisite-dependent phase validity is marked invalidated. Archive restore preserves this distinction. Reattaching prerequisites revalidates extant physical attachments without inventing operations.

The PC source now computes assembly_progress; the integrated token carries observed process states and derived DAG state separately in the base layer. Expert display and Unity JSON map the same versioned definition reference and progress. A receiver-only test confirms the DAG fields are recoverable from scene-token-integrated/1 without reading pc-support history. Multiple recent rejection observations are retained; the current event is primary for expert review.

See docs/scene-token-assembly-state-semantics-20261217.md and docs/assembly-dag-workflow-integration-20261217.md. Unity Editor/Quest are unavailable; C# DTO is statically updated but not compiled/run in Unity. Latest full-suite status is being refreshed.

Verification update: python -B -m unittest discover -s Tools/tests completed **580/580 passing** in 58.197 s after the physical/logical state fix, integrated-token mapping, Unity DTO mapping, concurrent rejection ordering, and matching regression updates. git diff --check and Python py_compile passed. Unity is not installed/on PATH and the workspace has no C# project or Unity assemblies, so Unity compilation/PlayMode remains unverified.

Current five-area estimate stays **83.8%** for now: this change closes a reliability contract and adds PC receiver coverage, but tasks 4–6 still have incomplete Unity runtime and support interaction work. Do not count the C# DTO as runtime-complete.

Additional static Unity integration review: PcReceiverView previously rejected any incoming Session ID change and the HTTP bridge ignored a new Session if its sequence restarted below the old sequence. It now clears the displayed object set on an active Session change, accepts the new snapshot sequence, exposes SessionId/assembly progress, and rejects snapshots from retired Session IDs. A Unity EditMode regression was added for session switch and stale-session replay. It was not run: Unity Editor is unavailable and this workspace contains no .csproj or UnityEngine assemblies. Python regression remains 580/580; C# remains static-only.

## Current restart pointer (2026-12-17)

Use docs/RESUME-CURRENT-20261217.md as the canonical checkpoint. It supersedes the earlier physical-cascade description and records the current 580/580 Python result, exact PC example, unverified Unity boundary, provisional progress, and ordered next tasks. Current progress remains 83.8% (98/95/66/81/79). Existing worktree changes are intentionally preserved.
