## 2026-12-17　PC支援とUnity形式の結合確認

[4層の契約・根拠・測定・残課題](docs/pc-guidance-continuity-20261217.md)。誤部品・誤取付先と模擬姿勢差の案内、逐次予測、履歴照合、Unity形式への発話挿入と再開を確認。実Whisper・Ollama、Edge 2画面、HTTP 1,200更新。Python 559/559（55.258秒）。C# 47ファイルは単体コンパイル成功。暫定96/95/65/79/78、均等平均82.6%。長時間のメモリ、Unity PlayMode、実マイク、Quest、実LANは未確認。研究評価は保留。

# Current unresolved integration issues (2026-12-16)

## 2026-12-17 resolved runtime defects

- [x] Candidate-wait delay caused by obsolete, in-flight Qwen inference blocking the single analysis worker. New Token receipt signals cancellation and closes the in-flight Ollama HTTP connection, allowing the latest observation to be analyzed.
- [x] Session-stop log race caused by background inference returning after its temporary session folder was removed. Shutdown now cancels active inference, marks late results stale, joins the analysis worker for up to 5 seconds, and reports an explicit error if it cannot stop.
- [x] Regression added for stale inference cancellation, active-inference shutdown, and HTTP connection close. Full Python test suite passed 521/521 on 2026-12-17.
- [ ] Validate cancellation against a real, deliberately slow Ollama response and repeat Session switching under sustained load; the current regression uses a controlled blocking mock.

## Latest regression status

The current results above supersede earlier runtime counts below; the older entries are retained as chronological records.

- [ ] Runtime output is still incomplete across task families: the 60-case projections generated candidates in B/C/D/E/F at 0/5/15/15/15 cases per condition. Candidate generation is not scored accuracy. Workflow requirements in these fixtures remained unavailable; task/order judgments must remain `not_assessable` absent explicit requirements.
- [ ] Detail count is safe only when archive metadata proves complete sequence coverage for the requested operation/part filter. Validate archive completeness semantics against a durable production event log before relying on counts.
- [ ] Delta and checkpoint routes have PC tests, but 256-boundary traffic, lost delta detection, automatic checkpoint request/resync, reconnect, duplicate/reordered live delivery and retention limits need a long-run transport test.
- [ ] The synthetic evaluator remains separate from operational support accuracy; no new cases or third-party labels were added.
- [ ] Unity runtime, two-device network, Quest, real speech, and human support effectiveness remain unverified.

- [ ] Runtime candidate availability remains 10/60 on D/E-before-detail/F regression projections; 50/60 correctly stop at missing information. Add general, evidence-backed interpretations for order/history/failure-count/target-conflict/support-result questions.
- [ ] Runtime detail-request generation currently covers a missing operation count. It does not yet issue scoped requests for all past-operation queries used by the frozen regression dataset.
- [ ] Test request/response loss across receiver restart and reconnection; test delayed/out-of-order correlated responses end-to-end. Timeout has a safe-abstention test; stale and duplicate are unit/integration protocol tests.
- [ ] Confirm producer semantics for required target pose and coordinate frame with Unity capture contract before presenting 2.5 cm as actionable instruction.
- [ ] Unity runtime, two-device network, Quest, real audio, and human support effectiveness remain unverified.

# 2026-12-16　F2・発話文脈統合後の残課題

- S5修正版の20/20は、元の合成20件を調整に使った後の開発結果。次は仕様と採点を凍結し、別作成/可能なら第三者ラベルの未見データで検証する。
- cache測定は同一プロセス辞書での故障注入。実プロセス間のcache同期、初期snapshot、ACK、lost response、再接続時のversion/digest照合は未実装・未測定。
- F2順序spineは10,000操作で約350 KBとなった。無期限全履歴は保持できないため、checkpoint/rollupと古い順序を問い合わせる回復性能の評価が必要。
- 参照型のroot依存はevent tableが欠けると棄権する。root同期費用は合成9 rootsで740 B。頻繁な重複root、event table既存配信、cache持続期間ではコストが変わる。
- 根拠package bytesはF2の別合成fixtureと発話setを行ごとに組み合わせたpayloadサイズで、同一Trialでの通信実測ではない。HTTP/TCP headers、RTT、compressionを含めない。
- 変更したC# DTOのUnity Editor compile/runtime/EditMode/PlayModeは今回未実行。ProjectVersion 6000.0.58f2と既存Editorライセンスentitlement問題は継続。Quest/二端末も未検証。

## 2026-12-16　発話コンテキスト比較後の残課題

- S5の合成v3結果は18/20だが誤対象1件、根拠IDが外部イベント台帳に依存する。台帳なしの模擬条件では10件を棄権し、50%一致。参照先を同梱する場合との通信量・遅延を実通信で評価する必要がある。
- S6は対象recall83.3%に対し誤対象3件。長い履歴だけでは安全な参照を保証しない。発話意図に合わせたイベント抽出・競合検出が必要。
- S2/S4/S5/S6は作者作成20例での結果。作業者の自然発話、複数の実部品、ASR誤認分布、ローカルLLM比較、支援判断精度、人への効果は未検証。
- 構成比較はコンテキストJSON単体で、全Scene Token・HTTPヘッダ・通信往復・実ネットワークを測っていない。
- Unity Project指定版6000.0.58f2はコードimport/buildまで。Editor license entitlementがなくEditMode/PlayMode未実施。人が既存の認証済みアカウントまたは組織管理者を通じて復旧する必要がある。版変更・ライセンス回避は行わない。

# 2026-12-16　F2 Unity bridge follow-up

- `PcReceiverView` のF2 DTO assertionと、Recorderパスによる読込はC#変更後にUnity Editor testを実行できていない。Batch Editorは有効なライセンスがなくexit 198。既存ライセンスを変更せず、利用可能なEditor環境でEditMode/PlayModeを確認する。
- 今回のPC模擬は合成Trial。同じUnity runtime経路の動作確認、FBXの実モデルでの位置・向き、実通信の遅延、2台の時計/接続、Quest 3を検証していない。
- F2の順序スパインは作業イベントに記録されたoperation targetと根拠IDを運ぶ。拒否(native)や因果関係などの全情報を代替するものではなく、目的別の追加情報とその通信コストは別途評価が必要。

# 2026-12-16　Unity版・ライセンス / 発話対象パイロットの限界

- 指定版はProjectVersionのUnity 6000.0.58f2。Unity Hubに2022.3.62f3もあるが、別版で開くとプロジェクトupgradeが起こり得るため変更・起動していない。Unity 6000.0.58f2 build/domain reload後、Editor entitlement不足でtest実行前にexit 198。Hubのログイン状態は未確認。人がauthorized accountでHub signin/license activationまたは組織管理者への問い合わせを行うまで、Editor/PlayModeは保留。
- 発話文脈ルールは12件の作者作成合成データで有望だったが閾値/語彙を手設計し、独立例ではない。誤ったASRの指示語化、多数物体、実際の把持トラッキング欠落、AIモデル判断との比較を評価していない。
- F2 speech contextの常時通信はv2合成14 Tokenで+2,914 B (+12.04%)。発話・失敗頻度に対する常時保持/状況依存/必要時取得の境界を測る必要がある。
- `PcReceiverView`の把持/拒否文脈読込、クリア動作、表示はC#変更後のEditMode/PlayMode未確認。

## 配置・復旧試験後に残る課題

- 32 ID中、姿勢変化は4件。全実メッシュ、同じ部品の複数接続、未観測と未取付の区別、57フレームすべての画面照合は未完。
- 台帳の再送は同期パイプ。最終照合自体が来ないときの監視、回線断から再接続までの時間、実端末は未検証。下段の中間履歴未回復は旧方式に該当。
- Unityのブラウザー連携が一度5秒以内にholdにならず再試験で成功。原因未確定。
- 配架・展示は指示対象と操作対象が全例で一致。画材整理は結果確認後の反例。独立した実作業映像や人の支援判断での検証が必要。

## 2026-12-16　今回の残課題

- 別プロセス受信試験は既存のブラウザー支援経路と別。欠落後に次の完全状態が来ない場合、切断や中間履歴は未回復。
- 字幕の「上田」候補は個別規則。誤認の自動訂正や未知語対応は未達。Qwen3は注目対象と発話対象を取り違えた例がある。
- 先読みは速度の有無で9/16のまま。観測に対応する実際の結果時刻、学習用の独立ラベルがない。
- 共有枠の個別帰属と30分同条件の比較が未完了。5時間運転と10%予備は未検証。

# 未解決事項

- PC版の受信判定は同一プロセスの送信元を参照する。二端末の時刻同期、認証、欠落履歴の再取得は未検証。ループバック専用。
- PCの位置一致は記録値との一致。実XR原点、手と頭の実追跡、画素上の位置、長時間負荷は未確認。
- 合成音声「上板」が「上田」になった。字幕をそのまま根拠にしない。制限環境ではWindows音声認識が空の結果を返した。
- 開発用の質問は有限。順序、時刻、未収録の工程にも要約が通用するか不明。人の作業改善と情報保持率は別に評価する。
- 枠消費の仮推計は未校正。並行実行や枠更新を含む差分をモデル個別の消費率として扱わない。
- 作業開始時点で main はローカルの origin/main に対し5コミット先行、14遅れ。多数の未コミット・未追跡ファイルがあり、統合・公開は保留。


## 2026-12-16 Long-session verification limits

- Long-session benchmark uses a richer synthetic operation record than the legacy F2 target_order payload. Its byte counts must not be directly compared with the prior 350,263 B / 10k spine figure.
- The 256-operation window/checkpoint interval is provisional. Receiver can reconstruct current state and exact recent order, but older exact order requires sender archive lookup or abstention.
- Payload counts exclude Python heap, HTTP headers, compression, retransmission overhead, real RTT, pose payloads, and network loss. Prototype is not wired into the production PC sender/receiver.
- Evidence reference/self-contained/cache comparison uses the tuned 20-case synthetic development set; no independent efficacy claim. Self-contained root availability assumes the containing Scene Token itself arrives intact.
- Unity 6000.0.58f2 runtime/Editor validation, two-device communication, actual work logs, speech audio, and Quest evaluation remain unverified.


## 2026-12-16 Integrated contract limits

- scene-token-integrated/1 is a provisional common projection, not the replacement runtime wire schema. Existing collaboration/1 remains intact.
- Resolved: the unified JSON Schema passes Draft 2020-12 validation using jsonschema 4.26.0; optional dependency is recorded in Tools/requirements-schema-validation.txt.
- --integrated-out is a receiver-process sidecar for pc-support snapshots. Checkpoint application is currently a local transformation function; sender/receiver delta/checkpoint exchanges are not connected.
- Unity C# does not yet read scene-token-integrated/1. Quest, two-device, real audio, and independent work-log evaluation remain unverified.

Resolved this turn: added the optional jsonschema dependency and validated the Draft 2020-12 schema and invalid-token rejection. Added same-PC localhost transmission to a persistent standalone receiver process, which derives support facts only from the integrated Token. Remaining: the parent keeps the source view for display/equality checks; no matched legacy comparison, direct detail retrieval protocol, two-PC transport, Unity C# integration, or delta/checkpoint protocol.

New findings: an integrated layer-1 projection previously duplicated rolling scene events and speech state, invalidating strict information ablation; this was corrected and tested. Single-case A–D results show situation-dependent information was needed for the deictic target/refusal query. E/F lack required archive/detail data and remain untested. Local Qwen3 4B repeated the input utterance once; safety gate rejected the candidate. Need broader frozen evaluation before changing the model prompt based on this one case.

## 2026-12-16 detail protocol follow-up

- E/F now run in an offline harness against the same one-case fixture. E sends a correlated request and receives a fixture archive response; F carries the fixture observations in the integrated Token. Neither is live process/network retrieval.
- In this scene, D, E, and F produce the same supported level-2 question; D uses 3,984 B versus E 5,272 B total exchange and F 5,907 B. This single case cannot establish D's general superiority.
- Still open: implement real sender/receiver detail retrieval, test unavailable/timeout/stale response/reconnect, and prepare the 12 different requested scenarios with separate gold annotations. Then freeze scoring and create new evaluation data.
- Qwen3 repeated the utterance once and was safely rejected. No robust rule/AI/hybrid comparison exists. Unity runtime, two-device, Quest, real speech, and human-effectiveness evaluation remain unverified.

## 2026-12-16 twelve-case matrix limits

- The 12-case A–F matrix and scoped one-event detail request pass as an offline, author-created structured-rule study. It does not execute the production PC support loop for every case.
- A uses `legacy-scene-projection/1`, a compact legacy-shaped input, not the production `pc-support/1` wire serializer. Compare normalized content bytes separately from envelope bytes.
- The 12/12 policy-correct count includes correct abstentions when a condition lacks the required layer or when the scene is fundamentally ambiguous. Answer coverage is 2/12 for B, 5/12 for C, 10/12 for D, and 11/12 for E/F/A; conditional answer accuracy in the constructed matrix is not a generalization estimate.
- Position/orientation correction values come from synthetic fixture relations and are structured suggestions, not verified physical assembly instructions.
- No real detail HTTP request, timeout/failure/stale/reconnect test, LLM or hybrid matrix, independent/third-party evaluation, Unity, audio, two-device, Quest, or human-effectiveness result.
# 2026-12-16 current blockers

- Runtime support evaluator gap: 300 real independent receiver-process inputs (B–F, 60 cases each) all return `needs_more_information` level 0. The layered synthetic fields do not map to runtime `latest_event`/`failures`/speech context. Need a documented adapter for observed facts/requirements/inferences, followed by new frozen runtime evaluation.
- Detail HTTP only completes the retrieval transaction: returned event detail is not yet consumed by `interpret_integrated` or the support candidate gate.
- Retrieval endpoint needs timeout, controlled failure, reconnect, stale/duplicate response policy, and explicit retry semantics. Current proof is same-PC loopback with a subprocess.
- The synthetic holdout-v2 is authored in the same project; it is not third-party, human, natural work-log, two-device, Unity, or Quest validation. v1 is a superseded pilot with one label correction.
- Condition A in the structured matrix is legacy-shaped, not the actual pc-support wire serializer. Byte comparisons across it and the integrated envelope are not content-only size comparisons.
- E's synthetic request overhead currently makes total bytes 837 B above F on this 60-case set. Need vary archive length, detail frequency/granularity and request overhead over live transport before claiming a use region.

Update: holdout-v3 supersedes v2 for current reporting. It uses fresh authored archetypes rather than copying the dev fixture's case objects. It remains synthetic and not independently authored by another evaluator. v1/v2 are retained only as pilots.
# Open integration issues (2026-12-16)

- Unity Editor 6000.0.58f2 is not available/running in this environment; Unity C# bridge compile/runtime remains unverified. Once license/Editor access is restored, attach `SceneTokenHttpBridge` with Recorder and SupportView references and confirm same-PC loopback exchange. Do not delete Unity lockfiles or change/bypass licensing.
- Python Unity bridge binds only to `127.0.0.1`, appropriate for same-PC Editor testing and not for Quest/another PC. A LAN transport needs separate endpoint/configuration, authentication, and network fault testing.
- Long-session packet projection is incremental, but F2 composition and other capture work still scan accumulated history. At 10k, F2 median was 33.690 ms and capture median 199.222 ms. Add incremental summaries and per-1k timing buckets.
- Browser `/state` polling accounted for 9,251,332 of 12,302,579 B in the measured 1k scenario. Explore a revision-based compact response or view delta without sacrificing state restoration.
- The 10k run's final projection matches full-history replay, but semantic checks for history, speech, support state, gaps, and reconnect under fault injection have not been run at that scale.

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


## 2026-12-18 PC-only status reconciliation

- [x] Integrated transport checkpoint routing at 255/256/257, checkpoint tail retention, and automatic checkpoint recovery after a failed delta have regression coverage (`Tools/tests/test_pc_support_loop.py`). The 10k localhost benchmark also crossed 39 checkpoint boundaries and matched full-history capture.
- [x] Scoped operation detail retrieval covers past-operation questions as well as operation counts, bounded by sequence and part; incomplete archive coverage remains unavailable rather than a total (`Tools/scene_token_interpreter.py`, `Tools/scene_token_detail_protocol.py`, `Tools/tests/test_pc_support_loop.py`).
- [x] Expert browser state uses `display_only` and forecast ID reuse. Corrected benchmark profile reduced total HTTP body 45.3% at 10k updates while preserving the same captured state.
- [ ] General task-family candidate availability/accuracy remains open; common-understanding projection tests are not an accuracy score. Do not tune against holdout answers.
- [ ] A localhost 10k replay is not a sustained soak, remote network/reconnect, lost/reordered packet trial, Unity/Quest runtime, microphone/ASR, or human-support result. Those remain pending.
- Latest full Python suite after the benchmark/UI/support updates: **581/581 passed**. Exact measurements and JSON artifacts are in [current resume](docs/RESUME-CURRENT-20261217.md).
