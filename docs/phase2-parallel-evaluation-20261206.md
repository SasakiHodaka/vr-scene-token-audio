# 実機収録待ちの並行評価

2026-12-06 JST。Windows、Python 3.14.5、研究リポジトリのHEAD `68bf959` とローカル作業ツリーで実行。結果は `SceneTokenLogs/phase2-plus-20261206/` に保存した。Phase 2の新規人手収録は未取得。

## Phase 7　同じ情報の表現方式を比較

既存の二つのケースを使い、生ログ、連番索引付きログ、全情報Scene Tokenを、同じ作業設定・観測・照会・正解で評価した。状態のみは情報の削減条件として計測した。索引は観測連番から行を参照できる実装で、照会前に全観測を再生する。受信側の照会処理は共通。正解は採点時にだけ使用。計測は共通の読み込み・検証後にメモリ内で30反復し、構築から照会までを一つの区間としても計測した。

| 方式 | 欠落ケースの正答 | 複数前提の正答 | 複数前提の非圧縮 B | gzip B | 複数前提の総処理中央値 ms |
|---|---:|---:|---:|---:|---:|
| 生ログ | 3/3 | 3/3 | 19,089 | 1,273 | 3.65 |
| 連番索引付きログ | 3/3 | 3/3 | 19,211 | 1,346 | 3.69 |
| 全情報Scene Token | 3/3 | 3/3 | 85,491 | 3,013 | 4.90 |
| 状態のみ | 3/3 | 1/3 | 48,685 | 2,059 | 4.41 |

誤断定は全方式0。複数前提で状態のみは2問を保留した。全情報Tokenは複数前提ケースで受信側の成果物復元が0.81 ms、生ログは1.92 msだったが、Token生成を含む総処理では生ログが短かった。gzip後も全情報Tokenの容量が大きかった。性能値はこのデータと全再生型の索引に限る。

発話の時点を固定する既存ベンチマークも再実行した。生ログ・索引付きログ・Tokenは各12/12、根拠追跡10/12。状態のみは5/12。既存の評価用要求16件に同一の選択情報を与える64比較と、構成契約13ケース118比較も再実行した。正解は試験用条件で、映像からの独立注釈には相当しない。

保存Questログでは、操作・工程の投影に対し、周期1秒で10,734 B、9イベントの発行待ちの最大は989.7 ms。イベント駆動は8,665 Bで、モデル上の発行待ちは0 msだった。これは観測時刻から発行境界までの算出値。イベント駆動の状態のみは進捗と件数、履歴付きは操作経緯を求める条件で候補になった。発話や連続姿勢への適用は新規収録で確認する。

## Phase 8　同一PCのHTTP送受信

保存済みQuestログから既存の `publish --follow --all-windows` と `serve --archive-received` を別プロセスで実行。送信開始時点で入力は収録終了済みだった。71区間、32,599観測の値と順序が一致し、途中1区間を除いたアーカイブは全履歴としての復元を拒否した。HTTPリクエスト本文は合計44,047,688 B、71回で再送0、往復中央値54.455 ms。ヘッダー、実回線の通信量、Quest内提示までの遅延、再接続・再取得は未測定。

## Phase 4・5・10の作業範囲

- 外部モデル接続は既存のHTTPS／ローカルAPI経路を確認した。接続先・モデル・認証が提供されていないため、実モデル呼び出しは未実施。
- Fusionペルソナは可視部品、空き取付点、互換属性から候補を作る。一方で候補の同順位がID順になり、既存評価設定は `selection_rank` で部品を選び、質問文も設定で固定する。Pythonの簡易作業台には磁石脚の固定工程がある。同じシード23の初心者で既存のヒント・直接指示を実行し、各32観測・9 Tokenと28観測・8 Tokenを得た。人の行動との比較やパラメータ調整は新規収録後に行う。
- 構成契約の合成ケースは共通処理の回帰確認に使える。未使用の実工程・別環境の測定と最終指針は今後の検証が必要。

## 再現

```powershell
$out = 'SceneTokenLogs/phase2-plus-reproduction'
$fixture = 'docs/fixtures/unity-observation-v1'
foreach ($name in @('shared-gap', 'multiple-prerequisites')) {
    $case = "SceneTokenLogs/dec12-cycle3/$name"
    python -B Tools/run_unity_representation_comparison.py "$case/observations.jsonl" "$fixture/automation-config.json" "$case/questions.json" "$out/$name"
}
$capture = (Get-Content SceneTokenLogs/quest3-review-pipeline-20261206-142513/capture-summary.json -Raw | ConvertFrom-Json).source.path
python -B Tools/compare_publication_schedules.py $capture "$out/publication-schedules.json"
python -B Tools/compare_integrated_composition.py $capture "$out/integrated-composition.json"
python -B Tools/compare_composition_contract.py docs/fixtures/composition-contract-cases.json "$out/composition-contract.csv"
python -B -m unittest discover -s Tools/tests -q
```

通信試験は二つの端末シェルで同じ試験用の `SCENE_TOKEN_PREVIEW_SECRET` を設定し、一方で `python -B Tools/scene_token_live_preview.py serve --archive-received "<新規JSONL>"`、他方で `python -B Tools/scene_token_live_preview.py publish "<保存ログ>" --config "<空オブジェクトを記載したJSON>" --follow --all-windows` を実行する。受信ログは `replay-archive` で復元する。元の実行コマンドと入力ハッシュは出力先の `transport-summary.json`、方式比較の入力ハッシュは各 `protocol.json` に保存した。
