# 2026-12-08 Scene Token研究の再開

研究の問いは、VR遠隔協調作業で、用途・受け手・作業段階に応じてどの観測を共有すれば、判断とその根拠を維持できるかである。題材はドローン組立で、履歴選択の別検証にはポンプ組立の合成事例を使う。

## システムの流れ

```mermaid
flowchart LR
    A["Quest 3 / Quest Link または PC自動操作"] --> B["Unity / Fusion SDK 作業観測"]
    B --> C["観測JSONLと部品・工程カタログ"]
    C --> D["Pythonで時間区間化・状態更新・Scene Token生成"]
    D --> E["既存v1 HTTPS送信・受信検証・PC表示"]
    D --> F["目的別投影・World Model照会・履歴取得"]
    F --> G["根拠と受信状態から判断・確認・保留"]
    G -.-> H["分離Unityの自動操作・音声実験への入力"]
    B --> I["SDK観測・取付結果・工程ログで評価"]
    G --> I
```

1. **観測**。Unity 6000.0.58f2 / FusionのPC収録で、部品、取付点、把持・解放、工程通知、位置姿勢、発話の開始・終了をセッションと時刻にひも付ける。詳細姿勢はオプションで1 Hz。音声は Windows日本語認識の収録中速報と、Play終了後のWhisper small処理を使う。
2. **Token生成**。Pythonの `unity_observation_pipeline.py` が観測を区間化する。`scene_token_collaboration.py` の既存v1はメタ情報と根拠辞書、区間末状態、区間内イベント、関係、外部参照を持つ。観測欠落や根拠不明は判断時にも残す。把持中の部品と発話で指している部品は別の値として扱う。
3. **配送と復元**。`scene_token_live_preview.py` が既存v1をHTTPSで送り、受信側でセッション、連番、重複、内容を照合し、最新区間をPCに表示する。同一PCの逐次配送を確認済み。全履歴・最新区間・中間欠落の比較、およびキャッシュ・差分からの復元はローカル評価でも行う。
4. **目的別取得と判断**。`scene_token_world_state.py` が部品・操作履歴・工程前提・発話関係を照会する。最初に受け取ったTokenに根拠が足りないときは、必要な観測を選び、`scene_token_projection_increment.py` の増分を使って受信側で復元する。発話終了時点以前の作業観測と、当該発話に対応する後着文字起こしを使う。関係の撤回・期限切れ・別発話への紐付けを検査し、判断できなければ確認・保留を返す。
5. **支援と評価**。分離Unityでは Python と Unity がローカルJSONでやり取りし、モデルやルールの候補に対してUnityの取付点、操作、SDK観測を記録する。取付成立はSDKで実接続を照合し、工程の完了は工程イベントで判定する。意味的空間音声は確認済みの発話対象や担当に応じて案内を変える応用で、Pythonの受信文脈からUnity音声へファイル再生で接続済み。実通話と一体化した聴取効果は今後の計測対象。

## 履歴取得の再現と固定窓の感度

既存の合成開発5照会（7根拠ID）で固定時間と固定件数を段階的に広げた。生成と配送形式は固定した。表のバイト数は5照会分の追加JSONの合計で、ベース・上り・通信ヘッダーは別途必要となる。

| 固定時間 | 保持・追加量 | 固定件数 | 保持・追加量 |
|---|---:|---|---:|
| 1秒 | 3/7・10,067 B | 2件 | 1/7・5,209 B |
| 2秒 | 4/7・18,705 B | 4件 | 3/7・9,169 B |
| 5秒 | 7/7・36,464 B | 8件 | 5/7・17,646 B |
| 10秒 | 7/7・50,774 B | 16件 | 5/7・31,587 B |

同じ5照会でWorld Model取得は7/7・4,053 B。全根拠を含んだ固定5秒に対する追加量は88.9%減った。過去事例に対する感度分析であり、5秒は設計値として固定していない。補足のv1では日本語の発話が破損しているため、この比較で使うのは既存照会から得た**観測ID**に限る。

別のポンプ合成セットv2の15条件を、本番呼び出しなしで再監査した。再取付で固定2件は1/3群・1,024 B、World Modelは3/3群・1,075 B、無制限取得は3/3群・4,161 B。次工程では固定2件が2/4群・1,018 B、World Modelが4/4群・1,449 B。発話対象の照会では固定2件もWorld Modelも2/2群・1,050 B。観測ギャップの1/1群はギャップを示す根拠で、過去操作の回復を意味しない。目的別取得の便益は照会の種類で変わる。評価結果は保持根拠と復元量であり、実モデル精度や実通信量は別計測となる。

```powershell
$out = 'SceneTokenLogs/resume-20261208-reproduction'
New-Item -ItemType Directory -Path $out | Out-Null
$fixed = @(@{Seconds=1; Count=2}, @{Seconds=2; Count=4}, @{Seconds=5; Count=8}, @{Seconds=10; Count=16})
foreach ($window in $fixed) {
    $g = 'docs/fixtures/semantic-grounding-v2'
    $h = 'docs/fixtures/semantic-operation-history-v1'
    $n = $window.Seconds
    python -B Tools/compare_scene_token_history_retrieval.py "$g/observations.jsonl" "$g/retrieval-development-requests.json" "$out/grounding-$n.json" --config "$g/config.json" --seconds $n --count $window.Count
    python -B Tools/compare_scene_token_history_retrieval.py "$h/observations.jsonl" "$h/retrieval-development-requests.json" "$out/history-$n.json" --seconds $n --count $window.Count
}
python -B Tools/evaluate_scene_token_retrieval.py docs/fixtures/semantic-retrieval-holdout-v2 "$out/holdout-audit.jsonl" --audit-only
```

## Unity一手試験の再調査

12月7日の `SceneTokenLogs/restart-preflight-20261207/groq-corrected-sequential-155721/unity/unity/report.json` は `TimeoutException: persona request 010` を記録していた。要求`010`の内容は `MoveHand`。このエラーは要求ファイルをUnityが待つ段階で発生するため、手の移動や取付位置の不具合を示す記録としては使えない。分離コピーに先行適用した180秒の要求待ちを、この日、管理対象の `Integrations/UnityCapture/PcAssemblyExperiment.Persona.cs` にも反映した。Python側では、操作結果の待機中にUnityが失敗報告を書いた場合に、その理由を伝えるようにした。物理移動の制限とAPI無料枠の制限は従来の実装に従う。

| 分離UnityのPC自動操作 | 結果 | 証拠 |
|---|---|---|
| ローカル規則・通常待ち | 操作9件、取付1/1、正常終了 | `SceneTokenLogs/resume-20261208/unity-local-retry/` |
| 同じ規則で取付先選択に60秒の待ちを挿入 | `Observe` 2.286秒 → `MoveHand` 62.671秒 → `Release` 64.303秒で取付成立、正常終了 | `SceneTokenLogs/resume-20261208/unity-delayed-local/` |

両条件とも602観測、SDK進捗ログは0から0.03226まで進んだ。取付結果は `persona-actions.jsonl` の `Release.attached` と `unity/report.json` で照合した。待ち挿入は `run_fusion_persona_session.run(..., 'F', choose_destination=...)` で行い、選択関数が60秒待ってから通常と同じ先頭候補を返した。旧45秒を超えて操作を再開できたことを分離環境で確認した。複数工程完遂とGroq接続時の一手完遂は今後の検証に残る。最初のローカル起動はライセンス関連ログが繰り返され、120秒以内に `ready.json` が出なかった。実行承認を得た環境で再試行し、上記2件を取得した。Python回帰テストは300件通過。

## 既存の実モデル結果と残課題

12月7日の有効な19件では、全情報条件と目的別条件の順に、対象正解4/19・7/19、意図正解19/19・17/19、必須根拠保持21/22群・21/22群、モデル入力106,188 B・99,517 Bだった。各条件1反復で、合成15件とUnity自動操作由来4件を含む。日本語が壊れた補足3件は採点から外れ、ポンプholdout-v2の新規実モデル評価も残っている。このセッションの環境にGroqキーは設定されていなかった。実モデル試験の再開は既存のセキュア入力と共有Free台帳の経路を使用する。

実機で新規のQuest作業を収録し、独立注釈と照合する段階が残っている。別PC配送の実測に加え、実機で質問してから支援が提示されるまでの時間、根拠不足時の保留、取付・工程への効果と音声の聞き取りを検証する必要がある。

- [設計・端末構成・詳細なシーケンス図](research-system-design.md)
- [実モデル19件の評価](semantic-composition-evaluation-20261207.md)
- [Unity一手試験と履歴評価の再開手順](retrieval-model-and-unity-pilot-20261207.md)
- [Quest 3実機検証手順](quest3-validation-phase.md)
- [意味的空間音声の構成](semantic-spatial-audio.md)
