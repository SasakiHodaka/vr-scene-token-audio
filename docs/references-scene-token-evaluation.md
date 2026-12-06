# 評価基準方式の一次資料と利用範囲

構造化ログ、イベントソーシング、作業文脈モデル、来歴管理、タスク指向の意味的通信の比較は[関連研究比較表](composition-precision-validation.md#論文での位置付け)を参照。

確認日2026-11-16。関連する考え方に基づく比較用対照の設計根拠であり、網羅的レビュー・既存最良法の選定完了ではない。外部コードやライブラリは導入していない。

|資料・一次リンク|確認した内容|今回の利用・限界|
|---|---|---|
|Thomas A. Funkhouser, RING: A Client-Server System for Multi-User Virtual Environments, 1995 Symposium on Interactive 3D Graphics, pp.85–92. [著者側書誌・概要](https://gfx.cs.princeton.edu/pubs/Funkhouser_1995_RAC/index.php)、[著者の研究ページ](https://www.cs.princeton.edu/~funk/ring.html)|仮想環境での状態更新メッセージと可視性を使う配信の説明|VRにおける状態更新・通信負荷の研究文脈。今回は概要確認まででPDF本文は取得拒否。可視性方式を実装・再現・優劣評価したとはしない|
|Glenn Fiedler, [Snapshot Interpolation](https://new.gafferongames.com/post/snapshot_interpolation/), 2014-11-30|送信側の状態snapshotから受信側で状態を再現する方式の技術解説|全状態送信候補の設計参照。査読論文ではない。補間・ネットワーク・描画は今回実装せず、観測直後＋定期点の対照を自作した|
|Martin Fowler, [Event Sourcing](https://martinfowler.com/eaaDev/EventSourcing.html), 2005-12-12|変更イベントの列から状態・過去時点を再構築する設計の説明|制限のないイベントログ基準と時間指定再生の設計参照。著者がdraftとする技術記事であり査読比較実験ではない。AVSP固有の新規性と混同しない|
|W3C, [PROV-DM](https://www.w3.org/TR/prov-dm/), Recommendation 2013-04-30|entity/activity/agentと生成・利用等の由来のモデル|ID・時刻・判定根拠の情報を基準方式から省かないための設計参照。PROV準拠・RDF実装・標準への適合試験は行っていない|

利用区分は全て設計参照。snapshotとイベント列の2候補を具体化したが、Scene Token固有の構造の利点を比較するには、同じ情報・推論規則を持つ最適化済みイベント/関係表現が必要。RINGのような配信先制御は情報表現とは別軸で、今回の応用除外方針に従って対象外とする。

読み取り範囲：RINGは書誌・概要のみ、Fiedler/Fowlerは上記記事の方式説明、PROV-DMはモデル説明を確認。原著の全実験の再現や全文精読を完了した記録ではない。採用結果はavsp-validation-protocol.md、使用箇所はTools/scene_token_validation.pyのproduce/receive/work_answer。比較コードは本作業で作成した。

## 構成再設計の調査（2026-11-16、文書のみ）

以下はscene-token-context-design.mdとscene-token-context-evaluation-plan.mdの設計参照に使用した一次資料。新しいAPI・コード・学習モデルを導入せず、実験再現も行っていない。既存で定義された要素と、今回検証したい利用契約を区別する。

|資料・版・リンク|確認した範囲と既存要素|今回の利用箇所・未確認範囲|
|---|---|---|
|Martin Fowler, [Event Sourcing](https://martinfowler.com/eaaDev/EventSourcing.html), 2005-12-12|Complete Rebuild/Temporal QueryとApplication State Storageのsnapshot併用の説明。技術記事・draft|状態＋変更列を新規としない根拠、索引付きログ＋checkpointを必須対照にする。全文実装の再現ではない|
|Tyler Akidau et al., The Dataflow Model, PVLDB 8(12), 1792–1803, 2015. [著者所属先PDF](https://static.googleusercontent.com/media/research.google.com/en//pubs/archive/43864.pdf)|§1.2 Windowing、§2の時間/窓の説明、§2.4の遅着・結果発行の説明を確認|窓・event/processing timeと遅着訂正は既存の問題設定。区間待ちを含める計画の参照。エンジン導入・性能再現・全実験精読は未実施|
|W3C/OGC, [Semantic Sensor Network Ontology](https://www.w3.org/TR/2017/REC-vocab-ssn-20171019/), Recommendation 2017-10-19|§4.3.2.4 phenomenonTime、§4.7.2.5 resultTime等の定義|現象の時刻/区間と観測処理時刻を分ける根拠。受付時刻と結果時刻はそのまま同一視しない。SOSA準拠実装・適合試験は未実施|
|W3C/OGC, [Time Ontology in OWL](https://www.w3.org/TR/2017/REC-owl-time-20171019/), Recommendation 2017-10-19|§3.4の区間関係、§4.2のbefore/meets/overlaps等の定義を確認|時間関係の区別と境界評価の参照。一般のintersectsと狭義intervalOverlapsを区別。OWL推論器は導入しない|
|Antoni Rosinol et al., 3D Dynamic Scene Graphs: Actionable Spatial Perception with Places, Objects, and Humans, RSS 2020, DOI 10.15607/RSS.2020.XVI.079. [著者PDF](https://www.mit.edu/~arosinol/papers/Rosinol20rss-dsg.pdf)|要旨、§IIIの層・object/agent・時間付き軌跡/関係の構成説明を確認|物体/人物/空間の関係表現自体を新規としない。比較候補Gは一般の時間付き属性グラフでありSPIN/DSG生成器の再現ではない。メッシュ生成・SLAM・検出精度を本研究の成果へ転用しない|
|Mengsu Ding, Muqiao Yang, Shimin Chen, Storing and Querying Large-Scale Spatio-Temporal Graphs with High-Throughput Edge Insertions, [著者arXiv 1904.09610v2](https://arxiv.org/html/1904.09610v2), 2020-10-20改訂（初稿2019）|要旨、§3.1のlocation/object頂点と時刻付きevent辺、問題設定を確認|イベントと時間付きグラフの組合せが既存である根拠。同論文の限定された辺モデルを、そのまま作業依存/発話参照を扱える実装とは見なさない。PASTシステム・索引・実験は未再現|

今回の研究候補は、有限のVR作業範囲における区間末の既知状態・直近変化・根拠付き関係の配送/照会契約と、その費用・情報欠落の検証である。上記既存要素の組合せだけで新規性が確立したとは判断しない。関係生成の精度、表現保持の精度、参照コストを別実験にする。

上記は特定節の確認記録であり、網羅的関連研究調査や各論文の全文・全結果の精読完了を意味しない。引用文の転用、外部実装のコピー、既存システムの再現実験は今回行っていない。

## 後続の最小実装への適用

scene-token-context/1のTools/context_scene_token.pyとrun_context_comparison.pyへ、上記の時間/根拠の区別、状態＋変更前値による再生、ログ/状態/時間付き属性グラフの比較という設計を適用した。利用区分は設計参照で、外部コード・API・エンジンの導入ではない。graphは基本的なノード/属性版/関係辺と索引の自作対照で、DSG/SPIN/PASTを再現したとはしない。[結果](scene-token-context-results.md)では索引付きログへの優位性を確認できていない。
