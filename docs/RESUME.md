## 最新の再開点：詳細観測・連続送受信・実機検証

研究の中心は，VR遠隔協調作業で目的・受信者・履歴条件に応じたScene Tokenの構成を明らかにすること。Unity・Fusion側に1 Hzの詳細姿勢記録を導入し，収録前に `Scene Token → Trial → Record detailed poses (1 Hz)` で有効化できる。部品・頭部はUnity世界座標，左右コントローラーはXR追跡原点座標を使用。閉じた区間の順次送信・受信保存・再生を同一PCで確認した。共有知識の版照合，根拠付きの質問候補，ペルソナの同一Play内の操作，独立注釈用照合器も利用可能。

最終確認はPython 267件，Unity EditMode 70件，PlayMode 25件。Fusion収録コードはコンパイル済み。次はQuest 3で通常操作を新規収録し，詳細姿勢の取得品質・負荷と目的別の必要性を確認する。実モデル，別PC・音声・Quest提示を含む統合試験，人による評価は未実施。手順は [Quest 3実機検証フェーズ](quest3-validation-phase.md)，実装変更は [引き継ぎ](handoff.md)。

## 次回作業：Scene Tokenの作業情報を研究概要へ反映

次の会議では11月30日15:01収録の65秒境界を使う。上部基板の取付は64.755秒で根拠ID末尾 `/30019`、Drone Assemblyの開始は64.796秒で `/30029`。近接時刻の観測であり、工程と部品の明示関係は未記録。保存点の `verification/meeting-token-65.json` にこの境界のToken全体と収録メタデータを収めた。音声通信では、発話→対象工程、聞き手→担当工程、工程→後続工程の関係を追加し、通常空間音声・一律緩和・関連発話のみ緩和の3条件で聞き取りと応答時間を比較する。音声制御はファイル再生で検証済み。実通話と聴取効果は未検証。[音声制御の構成](semantic-spatial-audio.md)

作業情報の基本構成を空間・操作・工程・取付関係と根拠に固定し、保存済み3収録で復元を照合した。研究概要には取付点から根拠をたどれる実例と、全履歴／最新のみ／中間欠落の更新後の結果を掲載する。次の検証は工程・部品・取付先を対応表に登録したQuest実機収録と独立注釈。仕様と数値は[構成比較](scene-token-composition-workbench.md#更新後の評価)。

## 今後の候補：発話終了ごとにWhisperで認識する

リアルタイム版は未着手。現行は収録中にWindows日本語認識で速報を出し、Unity Play終了後にWhisper smallで文字起こしを保存する。

1. Quest実機で「あー」と既知の短文を通常声・小声で収録し、発話時刻を記録する。現行の認識精度と、Play終了後のWhisper自動起動を確認する。
2. 実装時はPCの別プロセスにWhisperモデルを常駐させる。既存の発話検出で区間が閉じるたびに渡し、1件ずつ処理する。Unityは認識を待たずに描画と操作を続け、VR内は状態だけを表示する。処理が追いつかない区間はWAVを残し、収録後に回す。
3. Quest Linkの同じ作業でWhisperあり・なしを比較する。発話終了から結果までの時間、文字誤り率、無言区間の誤認識、CPU/GPUフレーム時間のp95/p99、欠落フレームと再投影を測る。暫定72 Hzでは1周期13.89 ms、Unityへの追加同期処理予算は0 ms。PCのGPUを使う場合も描画との競合を比較する。[フレーム予算と採用基準](quest-frame-budget.md)

## 2026-12-01 保存点：低音量の音声認識とQuest診断

11月30日17:34の試行では、84.68秒のQuestマイク録音と、位置・工程を含むScene Token 88個を保存した。操作は0件。発話検出を低音量に対応させ、Windows日本語認識器へ渡す音声を補正するようにした。同じ録音の発話候補5区間では、文字列が返った件数が補正前0件、補正後5件。元WAVと証跡ハッシュは保持する。正確さの照合と、音声候補のTokenへの追加は未実施。

Fusionに導入済み。次はQuest Linkホームを表示してから「Scene Token → 実験管理 → 支援なし → 実験開始」。作業台の表示、頭の追跡、部品把持、短い一文の発話検出と文字起こしを確認する。実験管理にはXR表示、追跡、両眼カメラの診断を追加済み。試験結果は[引き継ぎ](handoff.md)先頭。復元は最新保存先の RESTORE.txt を参照。

## 2026-11-30 最新保存点：音声付き実作業パイロット

研究概要の従来研究を3論文ごとに目的・方法・結果が分かる形へ修正し、参考文献を個別段落化。abstract-two-page.pdfを再生成し2ページを確認。次はQuestマイクで作業・発話を同時収録する。OSではOculus headset microphoneを検出。Unity Fusion Drone Training Captureシーンはロード済み記録がある。収録はまだ開始していない。保存点は `C:\Users\acd-pc67\SceneTokenBackups\research-checkpoint-20261130-172600-286459`（最新ポインター `C:\Users\acd-pc67\SceneTokenBackups\LATEST-vr-scene-token-audio.txt`）。Playでマイク連続収録・VAD発話WAVを自動保存する。詳細とUI手順は[音声付きパイロット保存点](checkpoint-2026-11-30-audio-pilot.md)。既存2 WAVは手動マーカー、文字起こし空、うち1件低音量。新規収録後はWAV品質/VAD/ASR/操作・工程との同期を診断。初心者VRと熟練者PCの完全な二者通話収録、独立正解による評価は未実施。

## 2026-11-25の保存点と再開順

次に進めるのは、Quest Linkの作業・日本語発話、別PCの熟練者画面、Photon Voice、実LLMを接続する一工程の通し試験。実操作用Fusionに観測・文字起こし訂正は導入済み。Photon Voiceはソースと配置メニューがあり、実験用シーンへの配置と両端設定が必要。準備から支援IDの照合までは[当日の操作順](unity-observation-integration.md#当日の操作順)、最新仕様と成果は[引き継ぎ](handoff.md)の先頭を参照。

直近のPython全体回帰229/229と、その後の構成・関係契約の対象試験10/10を確認。研究Unity EditMode70/70・PlayMode24/24、Fusion PlayMode18/18。最新の[保存済みQuestの構成比較](../SceneTokenLogs/composition-saved-quest-relation-path-20261125/composition.html)は1,596行、回答317・保留1,279、独立注釈による採点0行。同ログは通常組立1セッションで発話マーカー0。新規人手収録後に録画と独立注釈を結び付け、C1〜C6、64組合せ、受信条件、関係の代替を評価する。

保存先は `C:/Users/acd-pc67/SceneTokenBackups/LATEST-vr-scene-token-audio.txt`。元の作業ツリーに未コミット・未追跡の変更がある。復元はバックアップ内の `RESTORE.txt` に従い、別のディレクトリで行う。既存200項目台帳と優先60項目は維持する。

## Scene Tokenの構成比較を再開する

2026-11-25の再開確認でPython回帰217件がすべて合格した。Fusionの既定の `SceneTokenObservations` では、保存済み実機セッション `d3f735a78b154bfc9dac91d5aa6b4d49` より新しい実機評価候補は確認できなかった。11月25日の記録はPC自動実行。保存済み実機ログは正常に終了し、101,240観測、把持269、解放269、取付62、発話マーカー0。これより古い実行ログ6件は時刻の単調性検査で拒否された。次は[収録手順](../Evaluation/dec12-research-materials/trial-protocol.md)に沿ってQuestで通常組立を録画し、新規収録のJSONLと録画を同じ試行IDに対応付ける。

[構成比較の定義・手順・保存済みログの結果](scene-token-composition-workbench.md) が入口。Quest試行ランナーの `--composition` で比較画面・JSONを出力する。保存済み実機ログで7照会×3受信条件×12構成を確認し、252行中85回答・167保留。次は新規の通常組立、再取付、発話のログと独立注釈を同じ試行IDで揃え、要求記録と評価に接続する。

## 以前の保存点（2026-11-24）

まず [研究進捗チェックポイント](checkpoint-2026-11-24.md) と [引き継ぎ](handoff.md) の先頭を読む。現在の160項目は完了62・部分完了89・未完了9。S項目は51完了／19部分完了。No.34の4状態区別を実装しPython199テスト合格。過去の2,781比較と時間粒度等の結果は維持。新規Quest人手収録・映像独立注釈は未実施。次はプロトコル記載の通常組立、取付→取外し→再取付、明示／曖昧発話を別セッションで収録する。未コミット変更を保持し、作業ツリーを初期化しない。

## 2026-11-24 A4概要の改稿と単独実機パイロット準備

- A4概要の第3節・第4節を、配線開始前に基板取付を確認する例で改稿。表1に構成要素のキャプションを追加し、図1は照会条件からの構成選択と受信判定、図2はScene Tokenと双方向会話の経路を示す。編集用HTMLとPDFは Evaluation/dec12-presentation/abstract-two-page.*。PDFはA4・2ページを確認済み。
- 単独パイロットの事前確認では、保存済みUnity自動観測を同一PCに再送し、区間5を受理してプレビューがHTTP 200を返した（13,137 B、往復25.897 ms、1回）。記録は SceneTokenLogs/quest-solo-20261124-124937。新規の人操作ログ・別PC配送・判断期限の計測は未実施。
- 次回は同一PCの受信・送信待機を再起動してから、Quest Link → Drone Training CaptureをPlay → 部品を1つ取付 → SDK工程完了を確認 → Finish observation recording。元JSONLとPC表示の根拠IDを照合する。稼働中の待ち受けプロセスは保存物に含まれない。

# 次回の再開メモ

## ??????????????2???????

???????????? vr-scene-token-audio?????????????????????????????????? research-results-synthesis.md??????????????????????????????????????????

?AI????40???????????39??31????8?????????1??????????????????????? research-validation-followup.md ?????????????????????ZIP???????????????????????????????? Evaluation/dec12-presentation/abstract-two-page.pdf ????HTML?Quest?PC??????????????????0/40????????????

???: C:\Users\acd-pc67\SceneTokenBackups\research-session-20261123-151124??????????? RESTORE.txt ???????


## 作業区切り：発話・工程・部品の文脈復元比較

最終確認：比較追加後にPythonの全テストを再実行し、155件すべて合格した。

保存ログと明示指定の試験入力で、発話開始・終了・参照時点を観測連番で切り、発話対象と工程状態・部品位置の復元を比較した。関係分類に発話→部品（refers_to_part）と工程→部品（uses_part）を追加し、既存の観測ID、取得元、時刻を保持する。対象は指定より前に遡って確定させない。工程経由では一意に解決できる場合に限り、複数候補なら不明とする。

12問で生ログ・Scene Token・索引付きログは各12/12、根拠追跡10/12。状態のみは5/12。正答、保留、根拠ID、保存サイズ、30反復の照会時間は SceneTokenLogs/dec12-cycle3/speech-context-comparison.csv に保存。実行器は Tools/run_speech_context_comparison.py、試験入力と期待値は docs/fixtures/unity-observation-v1/speech-context-scenarios.json。詳細は docs/dec12-research-tracker.md。

再開時の確認は、Unity側の明示対象指定の取得方法、実SDKの完了通知とVR・PC間の時計対応。PCとVRの双方向音声、加工用音声の分離、緊急音声中継、意味的空間音声への遠隔接続は未実装。Unityの新規収録はEditorライセンス再認証待ち。概要とスライドの更新は保留。


## 最新方針：音声会話と作業文脈の表現・共有

研究テーマ「VR遠隔協調作業（意味的空間音声・通信手法）のためのScene Tokenの構成」。研究の問いは、音声で会話しながら進むVR協調作業について、発話と作業の文脈を受信側がどこまで正確に復元・共有できるか。AI助言の加工と意味的空間音声は、その作業文脈を使う応用例とする。

通常の音声会話は初心者VRと熟練者PCの双方向通話で直接届ける。熟練者が加工用に指定した音声は通常通話と分離し、Scene Tokenを参照する支援経路へ渡す。熟練者が明示した緊急指示は原音声を優先中継し、AIやToken処理を待たない。通常通話は支援処理中も継続できる構成とする。

構成は既存の5分類を基準とする。発話ID・話者・観測時刻はイベントとメタ情報、工程への発話対象と聞き手の担当は関係、部品位置は状態で表現できる。発話と作業イベントの時間関係は同じ時計で記録された観測時刻から導出する。別端末の時刻を比較する際は同期の方法と誤差を確認する。追加検討は、発話から部品への対象参照、工程と部品の対応、対象の取得元・根拠（明示入力と推定の区別）。既存仕様で表現できる項目を先に使う。

研究評価では、発話対象、発話時点の作業状態、担当との関連性、対応する部品位置を受信側で確認する。対象不明、発話中に工程が更新される場合、観測欠落を含め、事前の正解、判定保留、根拠IDを記録する。音声提示の使いやすさと助言加工の結果は応用評価として記録する。

適用実装の順序は、①双方向通話、②Tokenによる作業状況共有、③発話と工程・部品の関連付け、④加工用助言の音声分離、⑤適用・停止・保留の判断接続、⑥緊急音声の優先中継、⑦意味的空間音声の検証。遠隔音声の接続は未実装。既存の3図への反映は未実施。


## 最新チェックポイント：研究進捗と遠隔音声設計

研究テーマ「VR遠隔協調作業（意味的空間音声・通信手法）のためのScene Tokenの構成」。

- 保存ログで確認済み：Unity観測 → scene-token-unity-observations/1 → 受信・復元 → ローカルHTMLプレビューで根拠IDを展開。取付と工程完了は別々の根拠で扱う。独立した工程完了の例は自動試験マーカー。
- ローカル実装済み：工程状態・前提関係・根拠を参照した通常助言の適用／停止／保留。遠隔通信とVR提示への接続は未実施。
- 比較評価：保存ログの3方式では生ログ15/15、状態のみ6/15、Scene Token15/15。観測欠落・複数前提の追加試験は試験入力。直近の59行比較では、出力上の根拠ID除去で判定変化0/5、元の工程状態または前提関係の根拠観測除去で各2/5が保留へ。全体Python155件合格の記録あり。直近変更後は対象10件合格。
- 遠隔音声の設計案：初心者VRと熟練者PCは双方向の音声通話で質問・聞き返し・説明を続ける。熟練者が加工を指定した助言だけを別経路でAI支援へ渡し、Scene Tokenで対象と適用条件を確認する。加工用の原音声は通常通話へ流さない。明示フラグ付き緊急音声は原音声を優先中継し、Token・AI処理を待たない。これは最新の設計案で、既存の3図には未反映、音声通話・加工用音声・緊急経路は未実装。
- 保留：Unity Editorのライセンス再認証、新規実組立ログ、実SDKの工程完了通知、実機からPC表示までの通し確認。意味的空間音声と学習効果の実利用評価は未実施。概要とスライドの更新は保留。
- 再開時は研究比較の続きを優先する。評価の詳細は docs/dec12-research-tracker.md。遠隔図を触るときは双方向通話と加工指定の経路を反映する。


## 2026-11-19 研究サイクルと直近の検証

研究題目「（VR）遠隔協調作業（意味的空間音声・通信手法）のためのScene Tokenの構成」。

構成図の整理 → Scene Tokenの設計 → 実装 → 動作確認 → 比較評価 → 改良。確認済みの部分を維持し、問題が見つかった箇所を修正して再確認する。研究の中心はScene Tokenの構成とその妥当性。AI仲介、意味的空間音声、学習支援は有用性を検証する応用とする。

- 設計：通信の基本方針とTokenの5分類・7項目の候補は整理済み。3図の最終統一が残る。
- 実装済み：ローカルのToken生成・復元。既存の支援プレビューはローカル支援セッションを表示する。
- 保存ログで確認済み：取付のみで完了に変わらず、明示完了マーカーのある自動取得ログでは完了と根拠IDを復元。今回の既存テストは10件合格。
- 新規実機で確認済み：今回の一連の経路には該当なし。実SDKの完了根拠とPC画面からの逆引きは未確認で、第1段階全体は保留。
- 未実装・未接続：復元結果からPCプレビューへの入力、初心者から熟練者への直接通信、通常助言と作業文脈の接続、明示フラグによる独立した緊急中継。
- 評価：今回の仲介シナリオでの情報項目・表現形式の比較、意味的空間音声、学習効果の実験は未実施。過去の別条件での比較結果は各記録を参照。

優先順は、①復元した工程状態・イベントIDのPC表示、②新規Unity取付の収録と生成から表示までの確認、③直接質問、④通常助言とScene Tokenの関連付け、⑤熟練者が明示した緊急フラグでの原文優先中継。通し確認後に、同じ場面で情報項目を一つずつ外す比較に進む。

進捗報告には、前回からの差分、確認範囲、未解決点、次の検証を記す。「実装済み」「保存ログで確認済み」「新規実機で確認済み」「未実装」を明示する。


## 2026-11-19 作業再開チェックポイント

研究題目「VR遠隔協調作業(意味的空間音声・通信手法)のためのScene Tokenの構成」。進捗報告と概要は、作業情報の構成・復元と初心者・熟練者への支援を中心に書く。遮蔽・減衰・ローパスフィルタは説明から外す。ユーザー向け報告にファイル名・パス・参照リンクを並べない。

### 実装済み
- Unity/Fusionで位置、把持・解放・取付・解除、SDK工程を収録。発話と対象、担当、工程依存は明示入力。セッション、時刻、連番、根拠、欠測を保存。
- Pythonで1秒ごとのScene Tokenを生成し、工程・操作履歴・対象・担当・作業上の関連性を復元。関係の追加・更新・撤回に対応。根拠不足は保留し、欠落後は完全なチェックポイントから現在状態を復元。ローカルファイル経由でUnity向け出力まで接続済み。
- ローカル支援試作は、工程・前提・質問カテゴリ・つまずき・確認済み知識から、見守り、短いヒント、確認質問、熟練者引継ぎを選択し、字幕と登録済み録音を出力。熟練者PCプレビューに工程・前提・担当・直近操作を表示。
- 支援前後の状態・提示内容・根拠・成否・再試行・介入を保存。同一条件で失敗が続けば早めにヒントを出し、自力成功が続けば自発的なヒントを減らす初期ルールを実装済み。
- 別ブランチの組立自動化は32部品・31箇所の取付を3回完了。復元比較・データ量測定・シナリオ検査の実装と記録は以下の11月17日各節を参照。

### 再開するときの最初の作業
実際の組立SDK通知と支援用の工程IDを対応付け、組立観測・復元結果から支援コントローラーを更新する接続を一工程で通す。例は配線を始める初心者に、未完了の基板取付を確認するよう促す流れ。続いてVR内の質問と字幕、熟練者PCへの進捗同期と引継ぎ、助言後の結果記録をつなぐ。現在は観測・復元系と支援試作が個別に動作。新規の人によるVR協調作業収録、二端末・Quest単体、支援効果の確認は残っている。

### A4・2ページ概要
全体を構成できる執筆材料がある。紙面配分案は背景・目的15%、提案手法45%、実装と利用場面20%、動作確認と残作業10%、参考文献10%。提案手法に構成図を1点置き、配線前の確認を例に、観測→Token構成→復元→支援判断を説明する。動作確認は完成した経路を中心に記載し、支援判断はローカル試作として説明する。Word提出様式への配置と最新版の分量は未確認。

## 2026-11-17 Unity観測→Token→復元→既存音声接続（最新）

ユーザー指定で実観測取得への接続を実装。入口docs/unity-observation-integration.md。研究側SceneObservationRecorderと、実操作用Fusionの既存AssemblyCaptureRecorderへつなぐSceneTokenCaptureAdapterを追加/導入済み。SDK/Prefab/保存シーン/音響ロジックは保持。位置/操作/SDK工程/明示発話/独立関係/欠測をJSONLへ記録。Tools/unity_observation_pipeline.pyが1秒TokenとF/W/R復元、既存replay形式へ変換。新規Unity自動取得23観測6Tokenで作者15問F15/15 W12/15 R6/8、誤断定0。旧callback24件も正規化106観測78Tokenへ接続（独立期待値なしでaccuracy=null、発話/担当を追加しない）。新規人VR収録は未実施でマイルストーン4は未完了。Python155/155、研究Unity69/69・19/19、分離取得モジュール2/2・17/17成功。採用SceneTokenLogs/unity-observation-{automation,archive}-v1-final、選別Evaluation/unity-observation-v1。次は実操作側Drone Training Captureで記録し、明示マーカーと独立注釈を付けて評価。手順/ID/停止方法は新文書。実音声/二端末接続/Quest単体の検証は未実施。commit/pushなし。

## 2026-11-17 同品質の重複削減・欠落位置比較（最新）

ユーザー方針に従い両形式へ可逆compactレイアウトを追加し、同品質のJSON量/時間/単一区間欠落を比較。入口docs/relation-efficiency-results.md、事前契約relation-efficiency-protocol.md、Tools/relation_efficiency.py。checkpoint1/2/5/なし、F/W各195問、Rは全中間欠落位置を試して117問（旧78問とは分母別）。両形式/両layout全48条件の応答一致・誤断定0。正答F195/195/195/195、W195/117/39/39、R117/78/0/0。Token毎区間103295→91406 bytes(11.51%減)、ログ106286→94306(11.27%減)、内容は完全可逆。時間差は小さく高速化は主張しない。品質signatureと同品質非劣解を保存。採用SceneTokenLogs/relation-efficiency-v1-final、選別Evaluation/relation-efficiency-v1-final、2912JSON hash照合、Python145/145成功。初回-v1は不要コピー整理前の診断で性能不採用。旧形式/Unity/実観測/音声接続に変更なし。次は実観測の取得/注釈契約を準備して模擬と分離評価。commit/pushなし。

## 2026-11-17 関係構成・索引付きログ比較（最新）

ユーザー指定で同情報・同F/W/R・同checkpoint機会の比較を実装/実施。入口docs/relation-log-comparison-results.md、事前契約docs/relation-log-comparison-protocol.md、Tools/relation_log_comparison.py。既存13作者ケース195問（R78問）。checkpoint1/2/5/なしの正答は両形式共通でF195/195/195/195、W195/117/39/39、R78/39/0/0。全24条件誤断定0、応答全体一致。Fは差分のみ再生可、欠落後基底なしは保守的unavailable、完全checkpoint＋後続連続更新で再開。正本=更新宣言、cache=関係/工程/根拠snapshot、関連性=導出。全発行bytes token103048/70496/37062/21227、log106039/73487/40053/24218。形式固有の復元精度優位は未確認。採用SceneTokenLogs/relation-log-comparison-v1、選別Evaluation/relation-log-comparison-v1。1352JSON hash照合、Python136/136成功。旧context/audio/relationsとUnityは変更/統合なし。次は独立正解・細粒度有効性/部分復元・長いシナリオを検討。commit/pushなし。

## 2026-11-17 独立基本関係の実装・比較（最新）

ユーザー指定で3基本関係の追加/更新/撤回と関連性導出を実装。入口docs/relation-lifecycle-results.md、Tools/relation_scene_token.py、run_relation_comparison.py。別実験形式scene-token-relations/1で、既存context/audio/Unityは変更なし。13作者シナリオ、0〜4秒、完全snapshot毎境界。deriveと同じ基本情報＋送信側関連性cacheのdirectを比較。両方式F/W195/195、R78/78正答、誤断定0、追跡判定全一致。全発行JSON derive98258/direct120698 bytes。採用SceneTokenLogs/relation-lifecycle-v1、選別Evaluation/relation-lifecycle-v1/report.json、312配送hash検証、Python126/126成功。根拠参照先欠落は値とtrace_completeを分離。snapshotなしはunavailable（差分のみ再生未実装）。今回の全問一致は完全snapshot条件。次はsnapshot保持費用/契約と旧bridge統合前の同情報検証。音響高度化/実通信/Unity試験/commit/pushなし。

## 2026-11-17 情報構成・関係の設計整理（最新方針）

ユーザーの最新指示は機能追加よりScene Tokenの情報構成と関係の定義を優先。設計基準docs/scene-token-information-contract.mdを追加。状態/イベント/明示関係/派生cacheの正本と重複、refers_to・assigned_toの独立性、requiresの向きQ→前提P、更新/撤回/欠落、種類別有効性、5状態/適用外、指標の分母と全データ量会計を定義。現bridgeは既に基本情報からrelevantを導出しUnity派生ビューへ出すが、基本関係の独立更新/撤回は未実装。今回文書のみで新schema・受信器・実験・再テストなし。最後の機能試験114/114を維持。次は属性別保持条件と独立関係の期待値を固定してから比較実装。既存データ/形式/未コミット作業を保持、commit/pushなし。

## 2026-11-17 状態キャッシュ間隔比較（最新）

ユーザー指定で毎区間/2区間/5区間/なしを比較。入口docs/cache-interval-results.md、Tools/run_cache_interval_comparison.py。採用SceneTokenLogs/cache-interval-v1-final、選別Evaluation/cache-interval-v1/report.json。state_endだけ間引きbefore_known固定（前no_stateとはbytesが異なる）。bootstrap番号0に位相固定、最終強制なし。品質F87/87/87/87、W56/46/40/37（分母87）、R51/51/51/42（分母63）。全12条件誤断定0。F全発行JSON237135/198312/171640/156887 bytes。116投影hash照合、Python114/114成功。受信器は最後の欠落後のsnapshot＋後続イベントを順再生。旧cache-interval-v1は重複復元整理前の診断、性能は-final採用。運用形式/Unity/音響変更・commit/pushなし。次は位相/欠落位置依存性と独立注釈、同条件ログ比較。5秒が十分とは結論しない。

## 2026-11-17 F/W/R比較完了（最新）

今回のユーザー指示でF/W/R比較へ再開。入口はdocs/reception-ablation-results.md、実装Tools/run_reception_ablation.py、採用SceneTokenLogs/reception-ablation-v1/report.json。1秒・W最終区間・R中間1区間欠落・再取得なし。密集4ケースは中間区間がなくR適用外。全情報/状態除去の正答はF87/87→87/87、W56/87→37/87、R51/63→42/63（各8問の適切な不明回答を含む）。全18条件誤断定0。現在状態は全情報F26/W26/R18問すべて正答、状態除去では26/13/14問。count/historyは履歴不完全時に保守的に棄権し、情報理論上の不能数とは呼ばない。Python108/108成功。Unity変更・性能比較・commit/pushなし。以下の「W/R未実施」は以前の保存時点の記録。次は独立注釈、保守性/欠落位置依存性、その後同一配送条件のログ比較。

更新：2026-11-17。作業場所：C:/Users/acd-pc67/vr-scene-token-audio。

## 研究方針

研究中心はScene Tokenの構成・必要意味情報・受信側復元。状態/イベント/関係に時刻・根拠・欠測を対応付ける。原音声は別経路、意味的空間音声は活用先。LPF/遮蔽の高度化、新しい運用Token形式、通信量削減を次の成果として先行させない。

## 完了済みと結果

- Pythonのcontext/1を生成・復元し、派生ビューをUnityへ渡すファイル再生を接続済み。C#の直接context復号やネットワーク通信ではない。
- 情報除去実験：全履歴F条件、11模擬ケース87問（既知79/不明8）。全情報87/87、状態キャッシュ除去87/87、イベント除去75/87、関係除去81/87、時刻除去71/87、根拠除去76/87。誤断定0。
- 状態キャッシュは全履歴から再生成できた。状態の意味情報が不要とは結論しない。イベント/関係/時刻/根拠について同一残存データ・異なる正解の対例4組を確認。
- 最終実行Python102/102成功。Unityは接続追加時のEditMode69/69・PlayMode15/15成功。除去実験ではUnity変更なし。今回の進捗保存では再テスト/新実験を行っていない。

## 正本・入口

|内容|場所|
|---|---|
|必要情報・問い・受信条件|docs/scene-token-information-requirements.md|
|情報除去の手順・結果・限界|docs/information-ablation-results.md|
|実験コード|Tools/run_information_ablation.py|
|固定入力/作者期待値|docs/fixtures/information-ablation-v1/suite.json と同ディレクトリ|
|採用した全投影・レポート|SceneTokenLogs/information-ablation-v1-final/|
|選別保存したレポート|Evaluation/information-ablation-v1/report.json|
|Python→Unityの接続仕様|docs/scene-token-audio-bridge.md|
|接続済みシーン|Assets/Scenes/TokenConnectedAudioPreview.unity|
|詳細な作業履歴|docs/handoff.md（古い「未実施」記述は履歴）|

## 次に行うこと

1. 現在の87問と結果を確認し、本評価で必要な問いを固定する。現在は作者作成の開発評価で独立正解ではない。
2. 独立注釈のため、観測資料・問い・回答基準を用意する。第三者レビュー完了と取り違えない。
3. W（区間単独）/R（欠落復旧）について受信者が保持できる履歴、共有catalog、再取得予算、問ごとの鮮度を定義する。
4. 定義した条件で情報除去を拡張する。新しい条件の比較前に重複削減を先行させない。

未実証：独立データへの一般化、W/R、担当/関係更新と撤回、複数空間pair、実通信、Quest、参加者の理解改善、形式固有の優位性。既存contextが索引付きログより大きかった結果を維持する。根拠IDの追跡を信頼性の実証と呼ばない。

## 再開時の確認・実行

```powershell
Set-Location C:/Users/acd-pc67/vr-scene-token-audio
git status --short
git rev-parse HEAD
python -m unittest discover -s Tools/tests -p 'test_*.py'
```

保存時HEADは68bf959040cdad77d2da5bb519f50824f6cb84d7。コード・文書・評価に未コミット/未追跡ファイルがある。保持したまま再開する。Git著者は未設定で、設定変更・commit・pushはしていない。

実験を再実行する場合、既存結果を上書きしない未作成の出力先を指定する。

```powershell
python Tools/run_information_ablation.py docs/fixtures/information-ablation-v1/suite.json SceneTokenLogs/information-ablation-resume-new
```

Unityは6000.0.58f2。C#変更時はTools/Run-UnityTests.ps1で結果XMLまで確認する。実行ポリシー/ライセンス権限の制約があったため、前回は承認されたプロセス限定実行で検証した。保存のみでUnity起動・再試験は不要。

## バックアップと復元

最新保存先はC:/Users/acd-pc67/SceneTokenBackups/LATEST-vr-scene-token-audio.txtを参照する。各保存先にsource-and-evidence.zip、history.bundle、manifest.json、worktree-status.txt、差分、RESTORE.txtがある。

ZIPには未コミットのコードと実験結果を含む。bundleだけでは最新作業は復元できない。別の空ディレクトリへ履歴を復元して保存HEADに合わせ、ZIPを展開する。manifestのSHA256と削除済み追跡ファイル一覧を確認する。現在の作業フォルダーへ不用意に上書きしない。
# 2026-11-20 現状保存チェックポイント

## 研究の現在地

研究の中心はVR遠隔協調作業におけるScene Tokenの情報構成・選択原理。Scene Token v1と既存のUnity/HTTPS運用経路は比較基準として保持する。実機・Quest・別PC・外部LLM・人による独立評価は未検証または保留であり、合成ケースの結果を人間の学習効果や一般的な優位性として扱わない。

## 直近で保存した実装・評価

- `Tools/compare_composition_contract.py` と `docs/fixtures/composition-contract-cases.json`：構成選択器と判断器を分離したローカル比較。選択器は要求条件（作業・役割・進行段階・利用目的・期限等）から情報表現・配送方式を決め、期待値や判断器の参照項目を参照しない。比較基準の参照項目抽出方式、全情報方式、要求条件表方式を保持する。
- 評価は作者作成の合成ケース。全情報は判断器A/Bとも13/13、参照項目抽出基準はA 13/13・B 3/13、要求条件による事前選択はA/Bとも11/13。期限切れ・古い根拠の4判断は適切に保留し、誤断定0件。要求条件方式は12,510 B/48項目、全情報は7,058 B/84項目。ケース数が少なく、表現方式によって全情報より大きくなる場合もあるため、優位性は未確立。
- 位置の相対値、発話対象、操作、工程状態、対象関係を単独で変化させる合成対照を追加。相対位置の変化はA/Bの判断を変え、発話対象と対象関係はB、操作はA/B、工程状態はBの判断を変えた。作業現場での有用性を示す結果ではなく、実観測の独立評価も未実施。
- 構成選択の統合仕様は `docs/scene-token-composition-contract.md`。既存v1変換・Schema検証を利用し、実験用エンベロープにsession、観測時刻・版、照会版、根拠ハッシュを持たせる。ローカル初回配送と追加取得、期限・鮮度による保留を扱う。従来Unity実運用経路との統合や実通信は未実施。
- 図は `docs/research-system-design.md` と `docs/figures/research/`。構成・システム・データフロー・アクティビティ図を更新し、SVG/PNGを出力。設計段階とローカル試験実装、未検証の実運用経路を区別する。
- 独立採点用40件は `SceneTokenLogs/research-framework-review/independent-review-submission.zip`。ZIPは回答用入力・採点基準・空の回答様式で、作者の正解キーを含めない。回答はまだなく、独立採点0/40。ZIPのSHA-256は `4d95e60f770660c0cdc50b9ad293f641ad832a4e50670c0bca98d1e1ce7a4722`。回答取込器は `Tools/import_scene_review.py`、未回答の取込状態は `SceneTokenLogs/research-framework-review/independent-import-status.json`。
- 直近のPython回帰確認は179/179件合格。これは実装試験であり、研究仮説や人間への効果の証明ではない。

## 再開時の次の作業

1. `git status --short --branch` を確認し、保存時の未コミット変更を保持する。現チェックポイントでは `main` が `origin/main` に対して4件先行・13件遅れ。自動的なpull/pushや履歴書換えをしない。
2. 新しい実験を始める前に `docs/scene-token-composition-contract.md`、`docs/research-evaluation-register.md`、本ファイルを読む。
3. 独立採点の回答が届いた場合のみ、ZIPを維持したまま `Tools/import_scene_review.py` で取り込み、回答者評価と作者の期待値を分けて分析する。
4. 次に必要な研究作業は、既存の独立採点パッケージの提出・回答待ち、異なる判断規則・未使用作業での選択表の妥当性評価、評価表と改善台帳への記録。実機試験は引き続き保留。

## 保存物

`C:/Users/acd-pc67/SceneTokenBackups/research-session-20261120-final/` にソース・資料・fixtures・Evaluation・SceneTokenLogsのチェックポイントを保存する。Unity/Pythonの依存キャッシュ `SceneTokenLogs/plot-tools` と `SceneTokenLogs/research-diagram-tools` は除外。`manifest.json` のSHA-256、`source-and-evidence.zip`、`history.bundle`、`worktree-status.txt` を照合して復元する。GitHubへのpushは行わない。

