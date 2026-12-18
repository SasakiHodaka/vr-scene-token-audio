# Scene Tokenの重複根拠削減と統合経路の時間分解（2026-12-16）

## Scene Tokenのサイズ原因と変更

Unity collaboration adapterは、全観測根拠レコードを`layers.on_demand_detail.evidence`へ格納していたうえ、同じ根拠辞書を`extensions.source_metadata.evidence`へ丸ごと複製していた。受信処理で根拠本文を読むのは統合Tokenの詳細層で、拡張側の根拠複製を参照するコードは見つからなかった。拡張側には互換性メタデータを残し、重複する本文の代わりに`evidence_location`を記録するよう変更した。

既存の同一Token（26,902 B）をそのまま複製し、拡張側の根拠重複だけを除いた制御比較：

| 項目 | 変更前 | 重複除去後 |
|---|---:|---:|
| Token全体 | 26,902 B | 16,917 B |
| 変更量 |  | −9,985 B（−37.1%） |
| 詳細層の根拠本文 | 10,058 B | 10,058 B |
| 拡張メタデータ内の重複根拠本文 | 10,028 B | 0 B |

根拠本文、ID、イベント情報は詳細層に残るため、この比較では根拠の情報内容を落としていない。除去したのは拡張領域の重複だけである。元Tokenの層計測は[既存サイズ分析](unity-token-size-deduplicated-20261216.json)に保存した。

変更後のUnity packet adapterも保存ログから実行し、`scene-token-integrated/1`を生成・検証した。今回の再生成物は15,878 Bだった。ただし、元の26,902 B成果物と現在のpacketではcatalog metadataが異なるため、この15,878 Bを厳密な同一入力比較には使わない。同一Tokenに対する正確な改善量は上の複製除去比較である。再生成物：[Token JSON](unity-capture-token-bridge-optimized-20261216.json)、[項目別サイズ](unity-token-size-optimized-20261216.json)。

## 処理時間の分解

`pc_support_loop.Session.send`と独立受信プロセスのログに各区間の時間を追加した。合成PC workbenchからの1,000位置更新、localhost HTTP、1,002交換（初回Token、998 Delta、3 Checkpoint）。同一系列の今回の総body量は8,619,703 B。

| 段階 | 中央値 | 95%ile | 計測範囲 |
|---|---:|---:|---|
| Token観測投影 | 15.166 ms | 28.611 ms | 観測フレーム投影・state作成の測定区間 |
| F2履歴要約 | 3.207 ms | 5.873 ms | F2 composition |
| capture全体 | 32.607 ms | 62.618 ms | 入力系列検証を含むcapture |
| 統合形式へのadapter | 0.130 ms | 0.170 ms | `from_pc_support` |
| Delta/Checkpoint生成 | 0.110 ms | 0.118 ms | transport payload構築 |
| Sender側HTTP往復 | 23.444 ms | 30.120 ms | localhost request/response |
| HTTP body serialization | 0.037 ms | 0.039 ms | request body encoding |
| 受信側delta・親側整合検査 | 0.488 ms | 0.638 ms | 独立受信前の処理 |
| 独立受信Python process往復 | 3.188 ms | 3.496 ms | JSONL pipe・検証・復元・解釈 |
| 受信側HTTP route全体 | 4.087 ms | 4.683 ms | route処理。最大102.452 ms |
| Senderの`send`全体 | 60.840 ms | 93.564 ms | captureから受信応答まで |

通信body量は変更前のベンチマークと同じ8,619,703 Bだった。今回の変更はUnity collaboration adapterに限られ、PC benchmarkは`pc-support/1`から統合Tokenを作るため、この1,000更新通信量には反映されない。

この計測ではDelta構築とHTTP JSON encodingは短く、観測系列の投影とlocalhost往復が相対的に大きい。時刻計測ログの書き込みも端から端までの`send`値に入る。これはPC同一機内の測定であり、別端末ネットワークの遅延ではない。10,000操作、メモリRSS、欠損回復時間は未計測。

完全な内訳：[実行結果JSON](integrated-http-1000-update-optimized-20261216.json)。

## 支援判断の既存ガードと並行処理

実運用の質問応答で使う`pc_live_context.compose_with_trace`は、`action`を`clarify`または`abstain`に制限し、観測済み取付拒否があるときだけ`clarify`を受理する。日本語の候補文は検証済みフィールドから作るため、AIの自由文をそのまま提示しない。R1〜R4の開発用出力にあった`no_action`は、この運用経路のAI出力形式では受理されない。一方、R1〜R4の位置条件を運用インタープリターへ接続したわけではなく、位置ずれに対するこのガードの網羅性は未確認。

AI処理は既にバックグラウンドワーカーで、PCの作業・状態更新経路と分離されている。`test_delayed_ai`はAIをブロック中に作業状態を更新し、古い候補が提示されないことを確認した。今回この処理の作り直しはしていない。

## 変更と検証

- `scene_token_integrated.py`: source metadataから重複根拠本文を除き、詳細層の格納位置を示す。
- `pc_support_loop.py`: capture/adapter/transport/HTTP/受信処理の区間時間を追加記録。
- テスト: collaboration adapterで拡張根拠本文がなく、詳細層の根拠が一致することを確認。PC loopの時間ログの存在と値も確認。
- 実行: 変更後のUnity保存packet変換、1,000更新ベンチマーク。
- 未検証: Unity Editorライブ実行、Quest、二端末、ネットワーク障害復旧、10,000更新、実音声認識。
