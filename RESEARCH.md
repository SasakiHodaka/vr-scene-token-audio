# 構成原理と主張の範囲

- 妥当性　同じ投影に対して必要な正答が異なる二例があれば、その投影だけでは用途を満たせない。[画材整理の対](docs/placement-results.md) は途中順序の反例になる。全問正答だけでは構成の最小性は示せない。
- 効率性　要求・応答を含め、同じ正答範囲と期限で比較する。照会が少ないときの節約と、毎回照会時の超過を両方記録する。
- 信頼性　現時点の状態一致、全配送履歴の回収、元観測の完全性を別に判定する。支援の期限内に届かない情報は保留する。

## 2026-12-16　次の検証軸

1. 情報構成　同じ要約でも操作順序・時刻・発話対象が異なる反例を作る。
2. 情報取得　行為発生時と定期取得で短い変化を取り逃す条件を比較する。
3. 情報通信　質問頻度を変え、履歴の常時送信と照会の往復費用を測る。
4. 情報活用　復元・状況理解・支援・予測を分け、誤答と保留を追跡する。

[転移試験](docs/transfer-results.md) の古い設問との独立性は入力と作問担当の分離に限る。未知環境への一般化と人への有効性は別途検証する。

# Scene Token の研究目的

遠隔協調作業で、熟練者が「何が、いつ、どこで、どの根拠で起きたか」に答えるために必要な情報を特定する。AI支援、3D復元、通信制御は復元できた情報の使い道として評価する。

## 比較の原則

- 同じ観測列、時点、照会、正解を使う。現在状態、イベント、把持回数を分け、部品別要約が全操作履歴と同じ回答をより少ないバイトで返せる範囲を調べる。
- 情報保持率は固定質問に対する正答数を全問数で割る。未取得・保留も分母に残し、誤答と分ける。観測が欠けたときにゼロと断定しない。
- 入力から正解を分離し、試験用部品名や工程を共通仕様に埋め込まない。送信前JSON、実通信本文、処理時間、描画通知を別計測する。
- [PC探索条件](docs/e1-pc-plan.md) は開発用。独立した質問と未使用収録で再評価し、Quest 3 では映像からの独立注釈と比較する。人の作業改善は別に測る。

[仕様](DESIGN.md) ・ [結果](RESULTS.md) ・ [次の検証](TASKS.md)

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
