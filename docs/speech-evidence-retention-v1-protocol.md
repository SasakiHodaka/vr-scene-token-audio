# 発話根拠の保持方式比較 v1

この比較は、既に規則改善に使った20件を開発データとして利用する。独立評価とは扱わない。S5の予測結果を固定し、対象候補の根拠だけを以下の形式で変える。

1. **参照型**: `event_id` のみをTokenに含め、受信側のイベント表で解決。
2. **自己完結型**: `event_id`, action, part, target_id（存在する場合）, observed timeをTokenに含める。
3. **キャッシュ型**: `event_id`とroot digestをTokenに含め、受信側キャッシュのhit/miss/stale/expiryを判定。miss/stale時は1回の取得要求とroot応答で回復。

根拠イベントが明示的な観測事実 (`known=true`) であり、選択した部品IDと一致することを必須にする。根拠が参照不能、期限切れ、別session、競合、取得不能なら、候補を自動確定せず棄権に変える。

## 指標

- 20件上でのexact match、誤対象、棄権。
- UTF-8 compact JSONの統合F2 operation-order spine + 発話情報 + evidence payloadバイト数。
- キャッシュhit比率、fallback request/response bytes、論理RTT回数。
- 発話根拠キャッシュの欠損、同一ID内容競合、順序逆転、再接続session違い、期限切れを決定論的に故障注入する。
- Order spineの成長は別の合成イベントストリームで件数を増やしてバイト・シリアライズ時間を測定する。発話fixtureとは異なるため、相関や精度の比較には使わない。

通信サイズにHTTP/TCP/IPのヘッダは含めない。キャッシュhitでは過去にrootを同期済みである前提の転送量と、初期キャッシュ同期量を分けて記録する。miss回復は同一PC内シミュレーションであり、実ネットワーク性能ではない。
