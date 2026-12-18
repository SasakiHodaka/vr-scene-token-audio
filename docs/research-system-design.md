## 2026-12-17　PC支援とUnity形式の結合確認

[4層の契約・根拠・測定・残課題](pc-guidance-continuity-20261217.md)。誤部品・誤取付先と模擬姿勢差の案内、逐次予測、履歴照合、Unity形式への発話挿入と再開を確認。実Whisper・Ollama、Edge 2画面、HTTP 1,200更新。Python 559/559（55.258秒）。C# 47ファイルは単体コンパイル成功。暫定96/95/65/79/78、均等平均82.6%。長時間のメモリ、Unity PlayMode、実マイク、Quest、実LANは未確認。研究評価は保留。

# Scene Tokenを中心とするシステム設計

## 目指すシステム

分離Fusionでは、Unityの観測を別プロセスのHTTP受信記録から復元し、模擬熟練者のヒントを経て同じ物理セッションで取付を確認した。既存実装の全区間同期と、後処理での目的別イベント抽出の計測範囲は[構成要因の比較](research-composition-factors-20261208.md)に示す。

2026-12-08時点の実装構成と検証状況は[研究の再開記録](research-resume-20261208.md)を参照。

**Scene Tokenとは、VR遠隔協調作業におけるある時間区間の作業状況を表し、判断目的に応じた情報と根拠を組み合わせる情報単位である。** 区間末の状態、区間内の動作や発話、人物・部品・工程の関係を表現できる。支援側は、どの区間について何が確認でき、何が未確定かを根拠とともに受け取る。

```mermaid
flowchart LR
    W["初心者と熟練者のVR作業"] --> O["会話・空間・動作・工程を観測"]
    O --> T["Scene Tokenの構成"]
    Q["作業・人物・習熟度・時間と判断目的"] --> T
    T --> J["AIまたはルールによる判断"]
    J --> A["作業者への案内・熟練者への状況共有"]
    J --> C["根拠が不足した場合は確認・保留"]
    A --> W
    C --> W
    A --> R["支援前後の場面と提示内容を対応付けて記録"]
    C --> R
    O --> R
    R --> I["情報構成・提示内容・タイミングの見直し"]
    I --> T
    I --> J
    classDef research fill:#dff2e5,stroke:#387650,color:#173c28
    class T,R,I research
```

ドローン組立で「これはどこにつける？」と聞かれた場面では、把持対象と発話対象を別々に扱う。発話対象が未確定なら、どの部品についての質問かを尋ねる。対象部品と取付先を工程情報から確認できれば、初心者にはVR内で取付先を示し、熟練者には対象と作業状況を共有する。支援後の操作・工程の変化・再質問を、支援前の場面と提示内容に対応付けて記録する。蓄積した記録から、次の場面でどの情報を渡し、どの支援をいつ提示するかを見直す。

中心となる研究の問いは、**作業・人物・習熟度・時間や段階によって、ある判断と支援に必要なScene Tokenの構成がどう変わるか**である。意味的情報の抽出・通信では、必要な判断とその根拠を維持できる構成を選んで共有する。AIによる状況理解・作業支援・学習は、Scene Tokenの活用に位置付ける。意味的空間音声は、案内や状況共有の提示方法の一つとする。

### 最初に通す作業支援の範囲

- 一つの組立工程で、VR作業の観測を受けてScene Tokenを逐次生成する。
- 現在工程と対象部品を提示し、対象と取付先の根拠が揃った場面でVR内の位置を案内する。対象が未確定なら確認を返す。
- 支援に用いたToken、根拠、提示内容、提示時刻を、支援後の操作・工程の記録に対応付ける。

現状は実機での観測取得、保存ログからの構成比較とPC表示、同一PCでの既存逐次配送の確認まで進んでいる。上の作業支援の循環は次の開発目標であり、実機での統合は未検証。自動的な場面分割、発話対象の自動推定、適応型支援、学習による改善は将来構想とする。

## 現行の実装方針

研究の選択器と主要な採点は作業の照会を扱う。遮蔽を条件や採点項目に加えない。既存の捕捉・音声ルーティングには遮蔽を扱う経路があり、旧ログと既存の音声実装の互換性を維持するため保管する。位置・方向・距離を含む空間観測は引き続き利用できる。

## 必要精度と配送費用の検証用設計

[暫定仕様・評価結果](composition-precision-validation.md)。選択改善経路はローカル評価。ライブv1の既存工程引き継ぎは[固定表の接続](composition-frozen-validation.md)。

### システム構成

```mermaid
flowchart LR
    U["Unity作業観測"] --> V["現行v1"]
    V --> L["既存のライブ受信・PC表示"]
    F["合成観測をv1へ梱包"] --> S["ローカル構成評価"]
    Q["用途・必要精度・期限・根拠条件"] --> S
    S --> R["受信判断器 A／B／C"]
    R --> E["一致・保留・根拠・総量"]
```

### Tokenのデータフロー

```mermaid
flowchart TD
    O["観測値・根拠ID・時点"] --> I["必要項目を抽出"]
    Q["要求条件"] --> I
    Q --> F["精度・初回根拠・期限を確認"]
    I --> F
    F --> B["候補ごとの初回・要求・応答を符号化"]
    B --> T["適格候補のうち総量上限が最小の構成"]
    T --> D["版付き封筒・根拠または参照"]
    D --> J["受信側で根拠と版を照合"]
```

### 選択と復元のアクティビティ

```mermaid
flowchart TD
    A["目的と必要精度を受け付ける"] --> B{"必要な観測があるか"}
    B -- "不足" --> Z["保留"]
    B -- "あり" --> C["詳細・要約・参照・併用・全情報を比較"]
    C --> D{"精度・根拠・期限を満たす候補があるか"}
    D -- "なし" --> Z
    D -- "あり" --> E["初回と取得込みの費用を比較し配送"]
    E --> F{"受信時に版・期限・根拠を確認できるか"}
    F -- "いいえ" --> Z
    F -- "はい" --> G["受信側で判断"]
```

### 初心者と熟練者のコミュニケーション

```mermaid
sequenceDiagram
    participant N as 初心者
    participant U as 観測・Token
    participant S as 構成選択・受信
    participant E as 熟練者
    N->>U: 作業・対象の明示
    N->>E: 通常通話で質問
    E->>S: 用途と必要精度を指定（ローカル評価の要求）
    U->>S: その時点の値・関係・根拠
    alt 期限内に必要情報と根拠を取得
        S-->>E: 工程・部品・根拠を提示
        E->>N: 内容を確認して助言
    else 不明・不達・期限超過
        S-->>E: 保留を表示
        E->>N: 対象・状況を聞き直す
    end
```

## 固定表のライブ接続

```mermaid
flowchart LR
    U["Unity作業観測"] --> T["v1 Tokenの逐次送信"]
    T --> R["受信・区間検証"]
    Q["用途・必要精度・期限・根拠条件"] --> S["固定表で表現を選択"]
    S --> D["受信Tokenから判断用の項目を復元"]
    R --> D
    D --> J["判断器への入力"]
    R --> P["PCの作業状況表示"]
```

既存v1を受信し、用途と必要精度に対応づけた固定表の指定を受信側で適用する。同一PCでの工程引き継ぎの試験条件と結果は[固定表のライブ接続](composition-frozen-validation.md)を参照。

要求IDは[研究枠組み](research-framework.md)に対応する。図中の「確認」は自動取得、保存ログ、同一PC、小規模助言試験のいずれかを示し、その範囲を併記する。「保留」は実機・別端末の実証を再開するまで判定しない項目。

## 機能構成

```mermaid
flowchart LR
    U["初心者の作業・発話"] --> O["観測 R1"]
    O --> T["Scene Token構成 R2・R7"]
    T --> D["通信・復元 R2〜R4・R9"]
    T -.->|"ローカル試験"| Z["要求による事前構成選択 R7・R9"]
    Z -.->|"判断器から独立"| E
    D --> P["利用・支援 R4〜R6"]
    O --> E["評価 A・B・C R7〜R8"]
    D --> E
    P --> E
    E --> T
```

| 機能 | 入力 → 出力 | 主な実装・契約 | 確認した範囲 |
|---|---|---|---|
| 観測 | 操作・位置・工程通知・明示発話 → 観測JSONL | [Unity取得](unity-observation-integration.md) | Unity自動操作・保存済みcallback。発話は明示観測 |
| Scene Token構成 | 観測・作業カタログ → 区間Token | [観測変換](../Tools/unity_observation_pipeline.py) ・ [v1変換](../Tools/scene_token_collaboration.py) | 保存84区間の互換性 |
| 通信・復元 | v1区間 → 最新区間と表示、照会結果 | [HTTPS・PC表示](../Tools/scene_token_live_preview.py) | 同一PCのHTTP/HTTPS、認証・再送・遅着。別PCは保留 |
| 利用・支援 | 復元文脈・熟練者の指定 → 画面・助言候補・確認 | [助言入力と照合](../Tools/scene_token_advice_llm.py) | ローカルの生成例と負例。通話の接続・独立LLM採点は未検証 |
| 評価 | 観測・期待値・結果 → 評価行・改善判断 | [評価・改善台帳](research-evaluation-register.md) | 保存・合成・ローカルの比較。人の効果は未評価 |

| 構成選択の責務 | 要求ID | 再利用・追加点 |
|---|---|---|
| Context Collector | R1/R5 | Unity取得を再利用。発話・空間・工程は観測の範囲で扱う |
| Token Generator | R2 | v1生成器を再利用 |
| Context Requirement | R2/R4/R6/R8/R9 | 試験用の照会と期限、根拠条件を受け取る |
| Representation Selector | R2/R6/R7/R8 | 試験用の選択規則と既存の要約関数を使用 |
| Delivery Selector | R3/R4/R5/R9 | 試験用に初回・検証済みキャッシュ・追加取得を選択。原音声は独立 |
| Context Reconstructor | R2/R3/R4 | 保存v1・ログから照会対象を取り出し、既存の比較用回答関数を再利用 |
| Context Validator | R2/R3/R6/R9 | v1の照合と試験用のハッシュ・期限検査。欠落時は保留 |
| Evaluator | R7/R8 | 既存のA・B・Cへ、同入力の構成比較を記録 |

追加実装は[統合比較器](../Tools/compare_scene_selection.py)の中に置いた。表の責務は分割された新規サービスやUnityクラスを意味しない。

作業・人物・進行段階による必要項目の検証は、保存観測やライブ配信と別に扱う。合成観測からv1の状態セルと根拠を生成し、同じ照会に対して全情報・個別除去・固定・条件選択を比較する。図のローカル評価経路を利用し、運用経路との接続は追加していない。 [構成候補と対照試験](scene-token-selection.md)

| 責務 | 開始条件 | 例外と結果 |
|---|---|---|
| 観測 | 同じセッション・時計で観測を受け取る | 欠落を記録し、取付から完了を補わない |
| Token構成 | 区間確定・連番と根拠を照合 | 不整合を検出した変換は中断。発話や履歴が取得されていなければ空のまま |
| 通信・復元 | 同一セッションの区間を受信し、用途の照会条件を適用 | 再送・古い区間を区別。根拠不足は確認または保留。R9の期限依存は合成で検証、ライブ適用は未検証 |
| 利用・支援 | 対象、状態、鮮度がそろう | 既知の意味矛盾を保留し、候補は内容レビューに送る |
| 評価 | 入力・期待値・分母・期限を固定 | 未観測は欠測、未実施は未評価と記録 |

## 端末構成

```mermaid
flowchart TD
    Q["Quest・初心者"] -.->|"Quest Linkは保留"| U["UnityホストPC"]
    U -->|"自動取得JSONLからv1"| S["送信プロセス"]
    S -->|"HTTPS 同一PCで確認"| R["受信・プレビュー"]
    S -.->|"別PC配信は保留"| P["熟練者PC"]
    U <-.->|"Photon Voice 未検証"| P
    S -->|"保存v1で確認"| A["助言検査・内容レビュー"]
    U -.->|"保存観測だけを使用"| X["構成選択・同範囲の比較"]
    X -.->|"別判断規則を適用"| Z["ローカル照会・評価"]
```

同一PC試験の根拠は[逐次送信記録](collaboration-v1-live-preview.md)。通常通話と加工用助言は別経路の設計。緊急時の原音声経路も設計段階。

## Token内部

```mermaid
flowchart TD
    T["scene-token-collaboration/1"]
    T --> M["メタ情報・時計・区間・欠測・根拠辞書"]
    T --> S["状態・区間末の値"]
    T --> E["イベント・区間内の観測"]
    T --> R["関係・発話対象・担当・前提・撤回"]
    T --> X["外部参照・種類・ID・版・SHA-256"]
    S -->|"根拠ID"| M
    R -->|"根拠ID"| M
```

5コンテナは必須。各コンテナ内の内容は実際に得られた観測に従う。根拠辞書はメタ情報に含む。外部参照は指定可能で、実取得は別実装。差分などの比較は配送実験で行った。 [型・取得元・更新条件](scene-token-collaboration-v1.md) ・ [配送実験](collaboration-v1-evidence-delivery.md)

## データフロー

```mermaid
flowchart LR
    J["観測JSONL"] --> N["正規化・区間化"]
    C["作業カタログ"] --> N
    N -->|"観測Token"| V["v1アダプター"]
    V -->|"v1 JSON"| H["HTTPS POST"]
    H --> F["区間と根拠の検証・復元"]
    F --> P["PC表示"]
    V -->|"保存v1"| A["助言入力の抽出"]
    A --> B["生成候補と観測の照合"]
    V -.->|"保存観測"| E["構成選択・ローカル評価"]
    C6["用途・期限・根拠条件"] --> E
    E -->|"詳細・要約・参照・併用"| T["ハッシュ・期限を確認し照会"]
    E -.->|"同じ抽出結果"| W["C6〜C9の表現比較"]
    E -.->|"要求から事前選択"| X["項目・表現・配送を決める"]
    X --> Z["版・時刻・根拠を確認して別判断器へ"]
```

逐次表示は最新区間を使う。助言試験は保存v1を入力とし、ライブ表示から助言を自動配信する接続は未確認。

## 処理順序

```mermaid
flowchart TD
    O["観測を蓄積"] --> W{"区間が確定したか"}
    W -->|待機| O
    W -->|確定| V["v1へ変換して品質を検証"]
    V --> H["配送して受信検証"]
    H --> I{"区間の受信結果"}
    I -->|古い区間| K["現在の表示を維持"]
    I -->|新しい区間| P["最新区間を復元して表示"]
    I -->|セッション・内容不整合| X["受信を拒否"]
    V -->|"保存Tokenを助言に利用"| Q{"対象・状態・鮮度が十分か"}
    Q -->|不足・古い| R["確認または保留"]
    Q -->|十分| A["助言候補を生成して観測と照合"]
    A -->|矛盾を検出| R
    A -->|形式検査通過| U["提示前の内容レビュー"]
    V -.->|"ローカル試験"| D{"用途・根拠・期限・既受信"}
    D -->|初回同梱| G["詳細または要約"]
    D -->|保持済み・取得可能| L["差分または追加取得"]
    D -.->|"事前選択のローカル試験"| Z["判断器を呼ばず要求表から選択"]
    Z --> Y
    G --> Y["照会・根拠・通信量を評価"]
    L -->|同じ版・期限内| Y
    L -->|旧版・欠落・期限超過| R
```

受信検査で不整合を検出したTokenは拒否する。一時通信エラー時は最大3回送信。同一区間の同一内容は再送として受け付け、異なる内容は拒否する。

R9では、用途ごとの判断期限までに必要な観測が到着したかを判定する。作業表示の処理と緊急原音声経路の独立性は保つ。期限超過の保留は対照モデルで確認した。 [場面別の条件](scene-token-scenario-matrix.md)

## 発話と支援

```mermaid
sequenceDiagram
    participant N as 初心者VR
    participant E as 熟練者PC
    participant R as Token復元
    participant A as AI支援
    Note over N,E: 双方向音声と緊急中継は設計
    N->>E: ここに付けてよいですか
    E->>R: 対象・前提・現在状態を確認
    R-->>E: 復元値と根拠または不明
    alt 状況が不明
        E->>N: 部品や確認した状態を聞き返す
    else 加工を指定
        E->>A: 指定助言と復元文脈を渡す
        alt 根拠を確認できた候補
            A-->>E: ヒントや質問の候補
            E->>N: 内容を確認して伝える
        else 助言を保留
            A-->>E: 保留理由
        end
    else 熟練者が直接回答
        E->>N: 確認した文脈を伝える
    end
    N->>E: 自分の考えと次の操作を説明
    Note over N,A: 合成試行では次の行動と支援なし成功を別に記録
```

緊急指示は熟練者が明示指定し、原音声を優先中継する設計。Tokenを参照する処理やAIを待たずに届ける。音声・時刻対応・人の行動は実機試験の保留範囲。上の対話図は用途が決まった場合で、用途が不明な場合は照会内容を確認する。用途や期限が変わる場合の旧応答の判定はローカル時系列で確認した。 [時系列結果](scene-token-selection-validity.md)

## 図の配布ファイル

機能構成・データフロー・処理順序・発話と支援のPNGは発表用の要約版です。詳細な処理分岐と要求IDは上のMermaidまたはSVGを参照してください。

Markdown内のMermaidを原稿として使用した。

| 図 | SVG | PNG |
|---|---|---|
| 研究の改善サイクル | [SVG](figures/research-details/research-framework-svg-1.svg) | [PNG](figures/research-details/research-framework-png-1.png) |
| 機能構成 | [SVG](figures/research-details/research-system-design-svg-1.svg) | [PNG](figures/research/system-function-architecture.png) |
| 端末構成 | [SVG](figures/research-details/research-system-design-svg-2.svg) | [PNG](figures/research-details/research-system-design-png-2.png) |
| Token内部 | [SVG](figures/research-details/research-system-design-svg-3.svg) | [PNG](figures/research-details/research-system-design-png-3.png) |
| データフロー | [SVG](figures/research-details/research-system-design-svg-4.svg) | [PNG](figures/research/scene-token-data-flow.png) |
| 処理順序 | [SVG](figures/research-details/research-system-design-svg-5.svg) | [PNG](figures/research/system-processing-activity.png) |
| 発話と支援 | [SVG](figures/research-details/research-system-design-svg-6.svg) | [PNG](figures/research/novice-expert-communication.png) |
| 構成選択の改善前後 | [SVG](figures/research-details/scene-token-selection-svg-1.svg) | [PNG](figures/research-details/scene-token-selection-png-1.png) |

### 図の点検結果

| 図 | 実物で確認した内容と変更 |
|---|---|
| 研究サイクル | 横方向の工程数が多く縮小時にラベルが小さくなるため、連続する工程をまとめた。評価から要求に戻る矢印を確認 |
| 機能構成 | 5機能、評価への入力、Token設計への戻り、R9を確認 |
| 端末構成 | 横長で矢印の説明が縮むため、縦方向に配置し直した。Quest・別PC・音声の保留表示を確認 |
| Token内部 | 5分類と状態・関係から根拠辞書への参照方向を確認 |
| データフロー | 保存v1の4表現比較をオフライン評価として明示。ライブ表示・助言とは接続状態が異なる |
| 処理順序 | 古い区間、セッション／内容不整合、助言保留を区別。分岐ラベルを確認 |
| コミュニケーション | 助言保留の後に候補が提示されるようにも読めたため分岐を分離。熟練者の直接回答も明記 |

小さい画面やスライドへの配置では、SVGを拡大してラベルを確認できる。図と同じ要求・実装の対応は上の責務表、比較条件は[場面別構成表](scene-token-scenario-matrix.md)を参照。



## Latest system integration status (2026-12-17)

See [system integration status](system-integration-status-20261217.md) for the completed session restart/checkpoint recovery, current Scene Token and Unity transport contents, 537-test result, provisional progress, and remaining Editor/Quest/two-device checks.


## Implementation environment follow-up (2026-12-17)
Scene restoration and ASR backend findings are recorded in [environment recovery](environment-recovery-20261217.md). The existing PC support-history lookup remains retrieval/reuse, not model training. Unity scene validation and actual Japanese ASR remain pending environment access.

### Implementation update 2026-12-17
The local ASR implementation and measured output are recorded in [system integration status](system-integration-status-20261217.md). This is a system-development validation, not a research comparison experiment. Unity EditMode/PlayMode and Quest/device evaluation remain pending the required licensed/hardware environment.

The full development regression run after local-ASR integration completed at **540/540 passed**. Unity code compiles under the pinned Editor, while Unity Test Runner and hardware-facing validation remain pending a valid Editor license and device access.

Voice development update: VAD-triggered segmentation of continuous PCM and local browser read-aloud for approved support were added. The timing contract separates the scene event clock from audio sample offsets. Python **541/541** and JavaScript syntax checks pass; measured saved-WAV values and live-device limitations are recorded in [system integration status](system-integration-status-20261217.md).
