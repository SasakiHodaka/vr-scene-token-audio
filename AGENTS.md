## 2026-12-16　配置試験後の運用

[最新引き継ぎ](HANDOFF.md) から開始する。目的・省略条件・復旧期限を先に固定し、同じ観測の全量・要約・照会を比べる。設計用、独立作問、結果確認後の反例を別に記録する。平均、中央値、p95、最大と試行数を残す。モデル分担はAstraが設計と評価、Terraが受信基盤、Lunaが実装と実験。残量35%（最終評価25%と予備10%）を中間工程の打切目安とし、実表示を優先する。

## 2026-12-16　研究評価の更新

[引き継ぎ](HANDOFF.md) の先頭から再開。開発支援環境の追加より情報構成と信頼性を優先する。旧E1の64試行・832問と [卓上16例](docs/transfer-results.md) を分け、再現結果は新規成果に含めない。実装、動作確認、性能評価、人への有効性を区別し、チェックは根拠を示した範囲だけ更新する。5時間の配分案は仮説とし、共有枠の並行作業からモデル別消費を推定しない。

## 2026-12-16　Scene Token の基本運用

開始時は [HANDOFF.md](HANDOFF.md) と git status で現状を確認。以下の旧記録と重なる場合はこの節を優先する。研究の中心は [情報構成の妥当性](RESEARCH.md)。Quest 3 不在時はPC検証を進める。

|時間|担当 Medium|作業|仮消費|
|---|---|---|---:|
|0:00〜0:15|6.3 Astra|新規性・構成・比較条件・実装指示|25%|
|0:15〜0:45|6.1 Terra|UnityとPythonの連携、双方向支援、イベント通信|26.3%|
|0:45〜4:45|6 Luna|機能、実験、テスト、修正|20%|
|4:45〜5:00|6.3 Astra|評価、次の研究設計|25%|

CSV・JSON集計はPython、定型処理・ログ整理はローカルAIへ。外部送信や課金の既存方針を守る。時刻と残量の両方で切替を判断する。予定消費96.3%、残り3.7%は未検証。予備10%には6.3ポイント不足する。各工程開始時と大きな実験前に [利用枠CLI](HANDOFF.md) で予測し、10%を割る見込みなら高消費工程を短縮する。最終評価25%を維持する場合、残量35%で実装を切り上げる。消費が時間に比例する場合の試行案は順に13分、30分、244分、13分で予備約10.03%。実測で再調整する。

切替ごとに [進捗](PROGRESS.md)、[次の担当](HANDOFF.md)、[未解決](ISSUES.md) を更新する。研究判断は [研究目的](RESEARCH.md)、仕様は [設計](DESIGN.md)、優先順は [課題](TASKS.md)、測定条件と結果は [結果](RESULTS.md) に反映する。会話全体の再読を前提にしない。

# このリポジトリでの作業再開

## 2026-12-15　Mediumでの分担

- Codexは設計判断、分割、一括レビュー、統合に集中する。研究方針や分析はChatGPT・dotへの引き継ぎを優先し、未公開情報の外部送信・課金・Work起動には既存の確認方針を守る。
- 小さなPython変更は既存キューにまとめ、Qwen2.5-Coderで候補作成、Qwen3で一次レビュー、Pythonで候補検査と比較実験を行う。[独立実行手順](docs/local-batch-operation.md) を参照。調査はSerena・GitNexus等で必要なシンボルに限定。個別の進捗巡回や不要なエージェント起動を避け、終了時にbrief.jsonと差分をまとめて確認する。
- 品質基準は維持し、統合後に対象回帰試験を再実行する。変更点・試験・未解決を簡潔に報告。Mediumの同等作業比で75〜80%削減を目指す。計測不能・作業差・枠更新があれば達成率を出さない。

- 現行の実モデル試験は [Groq Free・Ollama評価手順](docs/groq-free-semantic-pilot-20261206.md)。Groqは確認済みのFree組織と共通台帳を使い、有料APIへ自動切替しない。キーは環境変数を使う。GPT-5.4 miniの手順は以前の記録。

- [指示対象・観測根拠・SDK工程境界](docs/semantic-grounding-linkage-20261206.md) を参照する。把持と発話対象を同一視せず、発話時点の関係・撤回・別対象を確認する。異なるSDK工程への移行条件はUnityの完了応答を使用する。

- 最新の [意味理解・World Model・Unity物理試験](docs/semantic-persona-evaluation-20261206.md) を参照する。優先は新規Quest収録と独立注釈、次に根拠付き実モデル比較と物理ペルソナ。通常収録プロジェクトを使っている間は分離コピーで自動試験を行う。

- 不足フィールドだけの追加取得・SQLite遠隔比較・情報除去の組合せは [2026-12-06評価](docs/projection-increment-evaluation-20261206.md)。同一観測版・時点・取得範囲を確認して投影を統合する。今後の優先は新規Quest収録と独立注釈。ペルソナの行動傾向の調整は実機結果に基づく。

- 目的変更・SQLite比較・ライブ差分の現在地は [2026-12-06評価](docs/dynamic-purpose-and-live-delta-20261206.md)。初期情報と追加取得を別計測し、照会の正解は採点にだけ使う。受信時点の状態再同期と、欠落を含まない全履歴の復元を区別する。

- 目的別構成と差分配送の比較は [2026-12-06評価](docs/purpose-and-delta-evaluation-20261206.md)。同一観測・照会・正解で比較し、保留の正否、圧縮前後、初期同期・差分、履歴欠落の回収条件を記録する。配送候補の保存アーカイブ評価とライブ通信は別の証拠として扱う。

- 2026-12-06の研究開発指示は [フェーズと実機手順](docs/quest3-validation-phase.md) と [共通評価台帳](docs/research-evaluation-register.md) を参照する。Phase 1の準備後、Phase 2の新規Quest収録と独立映像注釈を優先する。実機の観察に依存する変更は収録結果に基づいて行う。中間発表の日程を開発条件にしない。

- 研究目的はVR遠隔協調作業に適したScene Tokenの構成を明らかにすること。ドローン組立は検証環境として扱う。部品名・工程・質問の固定値は試験条件に置き、共通処理では取得した属性・関係・状態を使う。
- 反復回数より作業状況の多様性を優先する。開発条件と評価条件を分け、評価用の正解はエージェントへの入力から分離する。別作業環境での検証が済むまでは、その範囲の汎用性を主張しない。
- 現在の優先フェーズはQuest 3の通常操作による収録と復元の確認。ペルソナの新機能は一旦保留し、実収録で確認できた不足や行動の違いから次の改善項目を選ぶ。

- Quest Linkで新機能を設計する際は [フレーム予算](docs/quest-frame-budget.md) に従う。暫定72 Hzで追加できる同期処理予算は0 ms。音声認識の重い候補はPC側で収録後に検証し、収録中の採用前に同条件の実機比較を行う。
- 日本語文字起こしの主認識器はWhisper smallとする。Fusion実験はPlay終了後にPCで処理し、`experiment-whisper.jsonl` に保存する。収録中のWindows日本語認識は速報として扱う。

- 最新はdocs/unity-observation-integration.md。既存Fusion捕捉モジュールへ観測アダプター導入、Unity取得JSONL→Token→F/W/R→既存replayを接続。Python155/155、研究Unity69/69・19/19、分離捕捉2/2・17/17成功。採用unity-observation-{automation,archive}-v1-final。新規自動Unity取得と旧callback取得を、新規人VR収録/独立評価と混同しない。新規人収録が必要でマイルストーン4未完了。実操作側は元SDK/Prefab/保存シーン/既存遅延対策を保持し、追加ソースだけを導入。次はRESUME先頭。

- 最新はdocs/relation-efficiency-results.md。同品質を全応答signatureで定義し、両形式へ可逆構造省略を適用、欠落全位置を比較。F/W195問、R117問（旧78と区別）、Python145/145成功。採用relation-efficiency-v1-final、初回-v1は診断。内容/品質維持のJSON削減であり形式固有の情報増加や一般的高速化ではない。詳細・次はRESUME先頭。旧context/audio/relations/Unityは未統合。

- 最新はdocs/relation-log-comparison-results.md。事前条件protocol文書とTools/relation_log_comparison.pyで同情報・同配送・同checkpointのToken/索引付きログ比較を実施。Python136/136成功、両方式の全応答一致/誤断定0。新評価器で差分F再生と基底不足の保守的unavailableを実装したが、旧relations/1受信器やcontext/audio/Unityは変更していない。旧記述の差分未実装は対象実装を区別する。次はRESUME先頭。

- 最新はdocs/relation-lifecycle-results.md：別実験形式scene-token-relations/1で3基本関係の独立追加/更新/撤回と関連性導出を実装済み。13作者シナリオ、derive/direct両方式F/W195/195・R78/78、Python126/126成功。毎境界完全snapshot条件で差分のみ再生未実装。directは同じ基本情報＋関連性cacheでラベル専用方式ではない。旧context/audio/Unityは未統合。下記の関係未実装は当時の記録。入口はRESUME先頭。

- 最新方針は情報構成と関係定義の確立。設計基準docs/scene-token-information-contract.mdを参照。基本関係/導出cache、関係更新/撤回、種類別鮮度、5状態等は実装済みと混同しない。今回文書のみ、最後の機能試験114/114を維持。音響・通信の新機能より構成と復元の検証を優先。

- 最新後続はdocs/cache-interval-results.md：state_end間隔1/2/5/なしを同じF/W/Rで比較済み。採用cache-interval-v1-final、Python114/114成功。before_known固定で前no_stateとbytes定義が異なる。正答F87/87/87/87、W56/46/40/37、R51/51/51/42。固定した位相/欠落位置であり最適間隔と呼ばない。詳細はRESUME先頭。

- 2026-11-17後続のユーザー指示でF/W/R比較を実施済み。最新入口はdocs/reception-ablation-results.mdとRESUME先頭。Python108/108成功、SceneTokenLogs/reception-ablation-v1を採用。F/Wは87問、Rは中間区間を持つ7ケース63問。count/historyの保守的棄権を理論的不能と混同しない。下記のW/R未実施は過去の記録。音声機能を追加せず情報構成の検証を優先する。

- 最初に `docs/handoff.md` を読み、現在の作業ツリーと照合してください。引き継ぎの更新日は固定の記録であり、Gitの状態は再確認が必要です。
- 即時再開用の要約は `docs/RESUME.md`。進捗保存済みで、次は独立注釈の準備とW/R受信契約の定義。下記の古い「最新」「未実施」は当時の履歴として読み、RESUME・handoff先頭・情報除去結果を現在地とする。ユーザーの再開指示なしに新実験を始めず、保存時の未コミット変更を保持する。
- 最新実施済みは `docs/information-ablation-results.md`。F全履歴・作者作成11ケース87問で5種類の除去を比較。状態キャッシュはイベントから再生成可、イベント/関係/時刻/根拠はそれぞれ12/6/16/11問が回答不能、誤断定0。4組の同一投影/異なる正解を確認。Python102/102成功。評価専用投影であり運用形式変更ではない。独立注釈・W/R・形式優位は未実証。
- 最新研究方針は `docs/scene-token-information-requirements.md`。研究中心は必要意味情報の構成・伝達・復元。原音声は別経路。意味的空間音声は活用例で、LPF/遮蔽方式は固定せず高度化を優先しない。情報保持/復元/通信効率/活用可能性の4軸、受信側の問い・unknown/stale等・F/W/R条件を先に定義し、情報除去比較へ進む。最新追加は要件文書であり、新形式/新decoder/追加実験を実施したとは報告しない。
- 2026-11-17後続：現在の入口は `docs/scene-token-audio-bridge.md`。Python context生成/復元とUnity音響をファイル再生で接続済み。scene-token-audio/1は旧contextを内包し、発話対象/担当の明示関係を追加。Python受信側が復元しUnityは派生ビューを利用する。直接C#デコードや実通信ではない。Python92/92・EditMode69/69・PlayMode15/15成功。研究中心はToken構成を維持し、応用選択や音声効果と形式優位を混同しない。
- 2026-11-17最新指示で意味的空間音声を追加。入口は `docs/semantic-spatial-audio.md` とhandoff追記。過去の「応用は対象外」はこの追加範囲について更新。手動ラベル＋工程依存選択から音響提示へのローカル接続で、context wire・学習型意味通信・実機/人の効果は未実証。EditMode69/69・PlayMode12/12成功。
- 最新作業は `docs/scene-token-minimum-information-audit.md` の必要情報・重複・省略条件の整理です。A/B/Cの新形式は今回実装せず、既存wireの監査器のみ追加しました。現在84試験成功。Git著者未設定のためcommitは作らず、SceneTokenBackupsの検証付きZIP＋bundleで作業前保存を行っています。
- 最新ユーザー指示で、設計のみの段階から別版scene-token-context/1の最小実装・オフライン比較へ進みました。現在地は `docs/scene-token-context-results.md`。既存v1.1・旧データを保持し、大規模改修や支援機能追加は行いません。Unity/Quest操作を必要とする検証は今回対象外。77試験の機能検証と研究効果の実証を区別してください。
- 最新のユーザー方針はScene Token自体の構成・設計・妥当性検証が中心です。実機なしの作業を優先し、支援調整・受信者選択は応用として今回の対象から外します。現在の仕様は `docs/scene-token-avsp-spec.md`、評価は `docs/avsp-validation-protocol.md`。`docs/research-plan.md` は以前の要求を保持する資料です。
- 新方式の仕様は `docs/dependency-audio.md`、実験条件は `docs/experiment-plan.md` が入口です。`docs/architecture.md` と既存3方式のシーンは旧試作です。
- 研究計画で指定された事項と、実装者が置いた初期ルール・工程構成を区別してください。現ルールを評価用の正解ラベルとして流用しないでください。
- 次の実装対象・完了条件・既知の制約は `docs/handoff.md` にあります。既存の作業を捨てず、その続きから進めてください。
- Unityは6000.0.58f2。必要な実装変更後は `Tools/Run-UnityTests.ps1` でEditMode / PlayModeの結果XMLまで確認してください。ドキュメントのみの変更には再実行不要です。
- Git管理するUnityアセットには `.meta` を含め、Library / Logs / Temp / 認証情報を追加しないでください。
- 新しい進捗・判断・テスト結果・残作業は引き継ぎ文書へ反映してください。ローカル実装、シーン接続、実機検証、研究効果の実証を別々に記録してください。

- 2026-12-15以降の研究分担・利用量管理は [dot研究方針](docs/dot-research.md) と [再開記録](docs/RESUME.md) を参照する。
