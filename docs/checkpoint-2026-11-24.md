# 研究進捗チェックポイント（2026-11-24）

この文書は、研究再開時に成果・作業状態・次の実機操作を取り違えないための保存点である。研究題目は「VR遠隔協調作業（意味的空間音声・通信手法）のためのScene Tokenの構成」。研究の中心はScene Tokenの情報構成と判断可能性。遮蔽は対象外、音響制御・受信者選択は応用機能として扱う。

## 現在地

- 160項目の管理表は `Evaluation/dec12-research-materials/checklist-160.csv`。最新集計は完了62件、部分完了89件、未完了9件（計160件）。優先度別はS 51/19/0、A 11/50/0、B 0/14/7、C 0/6/2（完了/部分完了/未完了）。
- 直近のコード改善はNo.34「未観測・不明・該当なし・矛盾」の区別。状態照会の復元結果に `observation_status` を追加し、矛盾時は両方の元観測を根拠として残す。既存呼出側の `status` は互換維持。回帰テストを追加。
- Quest用試験手順、独立注釈、Q1〜Q14・構成除去・代替表現評価の起動方法、結果集計 `overview.md` の生成手順は `Evaluation/dec12-research-materials/trial-protocol.md` に保存済み。
- 直近の回帰結果はPython 199件合格。既存384件の判断結果とJSON容量に変更がないことを確認。既存の2,781件の延べ構成比較、時間粒度比較、14構成統合比較、感度分析は維持する。これらの条件数は独立試行数ではない。
- 最後の人手によるQuest試行は既存の単独組立セッション。新規Quest収録、独立映像注釈、発話を含む実機評価、別PCの遠隔協調、人による判断改善の評価は未実施。保存ログや合成データの評価を新規実機・参加者評価として数えない。
- 作業ツリーには多数の未コミット変更がある。保存時点のHEADは `68bf959`。既存の作業を破棄・一括初期化しない。GitHubへのpushはしていない。

## 研究成果として保持する数値と主張の範囲

- 既存実機ログ：101,240観測、494区間、把持269、リリース269、取付62、発話0。単独1試行であり、新規再現ではない。
- 既存評価：Q1〜Q6の384件、Q7〜Q14の120件、接続表現36条件、構成要因21条件、追加構成評価2,220件。合計2,781件は延べ比較数。
- 時間粒度・発行契機・保持形式、キャッシュ、差分、追加根拠取得にはそれぞれ有利・不利な条件がある。単一の構成が常に最小・最速とは主張しない。
- 汎用動的抽出／探索と同等になる条件がある。Scene Tokenという名前やJSON化だけの独自性、汎用方式に対する普遍的優位性は主張しない。
- 現時点で主張できるのは、評価済みの照会・受信条件では、判断目的・必要根拠・受信履歴により回答可能な表現と保留条件が変化し、状態・イベント・関係などの代替構成を比較できたこと。一般化と遠隔協調・対人効果は未検証。

## 次に行うQuest実機操作

実験は別セッションで保存する。録画を先に開始し、試行ID・観察者・録画先・部品と取付先候補をメモする。実物で確認できないID対応は未確定のままにする。

1. Quest Linkを接続し、Fusionプロジェクトの `Assets/Training/Scene/Drone Training Capture.unity` をPlayする。実行中の `SceneTokenAssemblyCapture` で `showManualMarkers` を確認し、生成された新しい `observations.jsonl` の保存先を控える。
2. **通常組立**を新規セッションで録画し、通常どおり組み立てる。SDK工程完了の有無を確認し、最後に `Finish observation recording` を押す。
3. **取付・取外し・再取付**は別セッションで、同一部品と取付先を映像に残す。取付→取外し→再取付の各時点を記録する。期待の意味は、現在取付数1→0→1、取付イベント累計1→1→2。SDKが取外しを許さなければ失敗をそのまま記録する。
4. **発話**は新しい発話IDで、対象を明示する質問と対象を指定しない曖昧な質問を別々に収録する。可能なら把持部品と発話対象が異なる場面、質問後に工程が変わる場面も録画する。対象の手動マーカーは自動推定の証拠にしない。
5. ログを見る前に、映像・独立観察から接続状態、操作、工程、発話区間・対象（明示／曖昧）、根拠時点を注釈する。実操作対SDK通知と、SDK通知対Scene Tokenの一致を別々に採点する。

実行入口とCLIの詳細は `Evaluation/dec12-research-materials/trial-protocol.md`。基本確認は次のとおり。

```powershell
$previous = 'd3f735a78b154bfc9dac91d5aa6b4d49'
python -X utf8 -B Tools/run_quest_research_trial.py inspect $log --different-from $previous
python -X utf8 -B Tools/run_quest_research_trial.py evaluate $log $out --task $sdkProcessId --evidence-kind new-quest --different-from $previous
python -X utf8 -B Tools/run_quest_research_trial.py evaluate $log $out2 --task $sdkProcessId --evidence-kind new-quest --different-from $previous --compound $compoundLabels --attachment $attachmentLabels --ablation $ablationLabels
```

注釈ファイルができた評価だけを実行する。評価器はレポート、実行記録、研究概要へ転記できる `overview.md` を出す。新規ログの試行ID・録画との対応を確認し、保存ログの再生を新規試行と誤認しない。

## 残存課題と再開順

1. 上記3種のQuest収録と、映像を先に使った独立注釈（人手が必要）。
2. 新規ログに固定済み評価器を適用し、SDK整合性と実作業整合性を別表で報告する。
3. 研究概要・発表資料に新規実機結果を反映し、未確認事項を明記する。
4. 別PC配送、通信量・端末間表示遅延、複数人・熟練者評価（対応機器・参加者・必要な手続きを要する）。

遮蔽に関する追加実装・追加評価はしない。既存の遮蔽コードは削除せず、研究範囲外として維持する。
