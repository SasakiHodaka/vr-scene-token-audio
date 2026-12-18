# Scene Tokenと作業結果による支援改善

2026-11-16。研究の中心はScene Tokenの状況表現・復元・妥当性検証に維持する。今回の追加は、その表現に結び付いた作業履歴から支援選択を調整する応用。LLMの導入、モデルの学習、実初心者への効果実証とは区別する。

## 実装した循環

```mermaid
flowchart LR
  T[Scene Token・工程スナップショット] --> B[試行開始・未判定チェックポイント]
  B --> P[固定ルール または 履歴適応]
  H[同じ初心者・工程の学習用履歴] --> P
  P --> A[見守り・ヒント・確認・引継ぎ]
  A --> O[実際の操作結果を明示評価]
  O --> J[JSONLへ非同期保存]
  J --> H
  J --> E[分離した検証・テストで比較]
  E --> R[独立した改善レビュー]
  R --> V[版付き方針の更新・ロールバック]
```

SceneToken自体の形式は変更していない。既存SceneTokenのスナップショットと外部で発行したToken ID・形式版、工程状態を試行へ結び付ける。今回Tokenの画像からの生成や実収録との自動対応付けは追加していない。不存在のToken IDや認識結果を自動生成しない。

## 保存する単位

`SupportAttempt`は次の情報を持つ。

|区分|保存情報|
|---|---|
|識別|trialId、attemptId、仮名初心者ID、セッション、工程、課題版、Token形式版、実データ／合成|
|支援前|Scene TokenとID、工程スナップショット、状態revision、習熟度、直近操作履歴|
|支援|判断イベントID、支援種別、文章、知識ID・版・根拠、開始からの相対時刻、字幕提示・音声待機の有無|
|結果|成功／失敗／未判定、観測者や実測ログ等の評価根拠、再試行数、熟練者への質問数・実介入、所要時間、支援後Tokenと工程状態|
|再現情報|固定／履歴適応、方針版とパラメータ、使用した過去試行ID、学習／検証／テスト区分、採用レビュー参照|

成功・失敗は`EndAttemptAsync`の明示入力であり、音声再生完了・LLMの返答・工程フラグだけから推定しない。未判定は履歴適応へ使わない。支援後の成功は因果効果の判定ではない。字幕提示は理解、音声待機は実音の再生や聴取の証拠ではない。

開始時にも未判定チェックポイントを保存する。終了後は同じtrialIdの完了レコードを追加し、過去行は書き換えない。中断した開始記録は未判定として比較器に残り、完了した開始記録は二重集計しない。開始チェックポイントには途中の全操作や支援履歴まではないため、強制終了で未保存の詳細が失われる可能性は残る。既存の操作収録を置き換えない。

## 段階1の履歴適応ルール

`HistorySupportPolicy`の初期版`history-rule-v1`は、同じ初心者・工程・課題版・Token形式版・習熟度・実／合成区分の、判定済み学習試行の直近5件を参照する。

- 末尾で失敗が2件続く：自主操作の確認時にも短いヒントを促す。
- 末尾で支援提示・再試行・熟練者質問／介入なしの成功が2件続く：自発的ヒントを減らして見守る。
- それ以外：既存の固定ルール。

明示質問、つまずき、前提工程の確認、Blocked時の引継ぎは自発的ヒントの削減対象から除く。習熟度は勝手に上げない。最小限の支援で自立した操作を増やすための開発用仮定で、これらの閾値を研究の正解にしない。長さ・詳しさ・何秒つまずいたかの最適化や機械学習は今回未実装。

`Fixed`も同じ記録形式を使い、履歴で自発的ヒントを変更しない。比較時は知識版・課題・対象者条件をそろえる。現ルールは初心者の状態に合わせた適応であり、モデルの重みを学習したという意味ではない。

## Unityへの接続手順

`Scene Token Audio > Create Training Support Preview`で既存ControllerとRecorderが同じオブジェクトに作成される。実作業の調整役から次のライフサイクルを呼ぶ。Recorder単体は自動収録を始めない。メソッドはUnityメインスレッドで呼び、Taskを同期Waitしない。

```csharp
// 実際に割り当てた仮名IDと実測Token・IDを使う。以下の名前は呼出元の変数。
recorder.Initialize(System.IO.Path.Combine(Application.persistentDataPath,
    "SupportLearning", "pilot-01.jsonl"));
recorder.mode = SupportPolicyMode.HistoryAdaptive; // 比較対照はFixed
recorder.BeginAttempt(learnerId, processId, taskVersion, tokenSchemaVersion,
    beforeTokenId, beforeToken, ResearchSplit.Training, synthetic: false);
bool startSaved = await recorder.FlushHistoryAsync();
// startSaved=falseなら保存状態を確認する。研究データが保存できたことにはしない。

// 既存Controllerへ操作・質問を通知すると、同じ試行内の支援判断が記録される。
controller.RequestSupport(questionEventId, processId, questionCategory, struggling);

// 作業後、観測した結果を渡す。未確認ならUndeterminedにする。
bool resultSaved = await recorder.EndAttemptAsync(observedOutcome, outcomeSource,
    afterTokenId, afterToken, retries, expertQuestions, expertIntervened);
// 新しいセッションや次の試行へ進む前にresultSavedを確認する。
bool closed = await recorder.CloseAsync();
```

同時に記録する試行は1件。Begin/Endを繰り返した後、最後にCloseする。セッションを変更する前にEndするか、`AbandonAttempt`で明示的に中断する。習熟度を試行途中で変えた場合は結果を未判定にする。支援判断が256件を超えた試行も記録不足として未判定にし、作業自体は例外で停止させない。

JournalはJSONシリアライズを呼出側、ディスク書込をバックグラウンドで行う。待機は128件、ファイル内レコードは最大10,000件（開始＋終了で2件）とし、満杯・重複・書込失敗を明示する。学習中は一致した直近の最大100件だけコピーする。読込・評価用履歴の凍結はセッション準備時に行う。上限到達時は履歴を消さず、明示的なアーカイブと必要履歴の移行を設計する。現在は全ログの自動圧縮・分散DB化はしない。

壊れた行やセッションをまたぐ学習／評価区分の混在は黙って読み飛ばさず拒否する。保存受付は永続化完了ではなく、`FlushHistoryAsync`／`EndAttemptAsync`の成功がファイルFlushの確認。OSキャッシュや電源断まで含む耐障害保証ではない。アプリ終了時にOnDestroyだけへ任せず、所有者がEnd/Closeの完了を待つ。

## 固定ルールとの比較

検証・テストを始める前に学習試行を保存し、`FreezeTrainingHistory()`を呼ぶ。その後は別セッションを作り、BeginAttemptのsplitをValidationまたはTestにする。評価中は凍結履歴だけを参照し、評価結果は次の判断へ入れない。同じセッションを異なるsplitに使わない。実データと合成データも混ぜない。

```powershell
python Tools/evaluate_support_learning.py <journal.jsonl> --split test --candidate-version history-rule-v1 --output SceneTokenLogs/support-learning/comparison.json
```

合成データの確認では`--synthetic`を付ける。比較器は初心者・工程・課題版・習熟度・Token形式版ごとに両方式の件数、未判定数、成功率、自立成功率、支援提示回数、再試行、所要時間を出す。片方の方式がない場合は差をN/Aにする。未来の履歴・評価試行を履歴根拠に使ったレコードを拒否する。元ログSHA-256を出力する。

この比較は記述的集計であり、実験のランダム割付、順序効果の統制、統計的な改善は自動検証しない。被験者内の学習や難易度差を支援の効果と混同しない。独立の実験計画に従い、条件と必要試行数を事前に定めて評価する。比較器の`adoptionEligible`は常にfalseで、成功率の単純上昇だけで採用しない。未判定の多さも評価する。

## 方針の版管理と更新

新しい閾値をJSONで定義し、別の方針版を付ける。`LoadPolicy(TextAsset, PolicyAdoptionEvidence)`は、現在版・候補版・検証／テスト区分・評価レポート参照・レビュー担当・独立レビューによる改善確認がそろう場合だけ更新する。合成評価だけで承認した方針は実初心者の試行へ適用できない。悪化時は試行間で`RollbackPolicy()`を呼ぶ。試行中の更新は拒否する。更新設定とレビュー参照は次の試行へ保存する。

レビュー情報は外部の人・評価工程が入力するメタデータで、コードが独立レビューを代行したり、trueフラグだけで実際の効果を証明したりはしない。初期方針は開発用で、改善承認済みではない。APIを経由しないInspectorでの直接変更は承認手順を迂回するため研究運用では行わない。再起動後の採用方針の復元は呼出元が同じJSON・レビュー記録を管理する。ロールバック履歴の永続レジストリ、自動モデル学習・自動採用は未実装。

## 実装範囲と次の段階

段階1の永続履歴・ルールによる履歴適応・比較器と、将来の更新に必要な版／レビュー／ロールバックAPIを実装した。学習済みモデル、強化学習、初心者AI／熟練者AIの自動実験はまだ導入しない。合成テストは記録・適応・分離の正しさを確認するもので、人の上達や支援効果の証明ではない。

次は実VR操作と実測Scene Tokenを対応付け、熟練者が確認した評価基準で結果を記録する。固定方式と履歴適応方式の同条件比較を実施し、未知の場面での自立操作・技能保持を評価する。Scene Tokenの情報欠落や復元誤りと、支援方針の選択誤りを別々に分析する。

## イベント中心の熟練者支援と個人別方策

Unityの「Scene Token → 実験管理」で「提案手法」を選ぶ。「詳細設定」で「イベント中心の収録・支援」「熟練者が支援を承認」を有効にし、安定した仮名IDを入力する。熟練者画面では工程・対象部品・根拠・操作履歴・支援候補を確認し、承認した候補を提示する。画面の利用者名は viewer で、実験管理のボタンからパスワードをコピーする。

UnityはSDKの作業イベントをその発生時に記録し、背景の姿勢取得を1 Hzにする。Python側はイベント行を読み次第評価し、位置や姿勢は周期処理にまとめる。処理時間、受信画面までの遅延、XRフレーム時間は、実機で同条件にして比較する。背景姿勢の低頻度化により高速な手の動きの再現精度が下がる可能性がある。

学習には作業者IDを付けた収録を使う。試行ごとに、承認・提示・提示後の観測を既存の export で結び付け、独立レビューのラベルを付ける。複数試行のJSONL行を連結し、次のように学習する。

    python -B Tools/scene_token_learning.py train reviewed-episodes.jsonl learner-policy.json --learner-id learner-A
    python -B Tools/scene_token_learning.py evaluate held-out-episodes.jsonl learner-policy.json

同じ作業者の2試行以上で一致した支援要否、行動、構成だけを採用する。個人別方策は工程・操作状態を含む観測文脈に一致する場合に使い、対象が不明な場合は確認可能な候補に制限する。学習に用いた試行への適用は拒否する。方策JSONを次の試行で実験管理の「学習済み方策JSON」に指定できる。

別PCから接続する場合は、同じ収録を二重に起動せず、既存の `run_scene_token_session.py` に `--listen`、`--cert`、`--key` と確認済みの `--knowledge` を渡す。イベント中心・個人別条件には `--event-driven`、`--learner-id`、`--learned-policy` を追加する。
