# 2026-11-30 音声付き実作業収録へ進む保存点

## 今回の進捗

- 研究概要 `Evaluation/dec12-presentation/abstract-two-page.html` の従来研究節を改稿。ChoiらのVR作業境界検出、山田らの遠隔作業における指示語、WengらのDeepSC-Sについて、それぞれ目的・手法・確認内容を簡潔に説明し、本研究との違いを記載した。参考文献は各項目を独立段落にした。
- PDF `Evaluation/dec12-presentation/abstract-two-page.pdf` を再生成し、2ページであることを確認。2段組と従来レイアウトを維持。
- ユーザーは音声を含む新しい作業データの収録を希望。Unityでのボタン順を案内したが、新しい収録はまだ開始していない。

## 現場環境の確認

- Windowsの音声入力一覧に `Headset Microphone (Oculus Virt...)` が検出された。
- Unity 6000.0.58f2 Editorは `C:\Users\acd-pc67\Downloads\fusion-vr-training-2.0.6` を開き、`Drone Training Capture.unity` をロードした記録がある。現在のEditor/Play状態は収録開始前に画面で再確認する。
- 実操作用の `SceneTokenCaptureAdapter` はUnity Play開始時にマイクを自動起動し、連続セッションWAVとVAD単位WAV、発話開始・終了を保存する構成。マイクエラーとASR未取込も観測に記録する。Quest/Oculusを含む名称の入力デバイスを優先する。
- 既存の2サンプルには12秒WAVと手動の発話開始・終了が各1件あるが、capture metadataの文字起こしとaudio hashは空。片方はかなり小音量。ASR意味・発話対象の正解は得られていない。既存サンプルを新規人手収録と扱わない。

## 次に行う作業

1. ユーザーがQuestを装着し、Unityで `Scene Token → Trial → No support`、▶ Playの順に操作。Game画面の「実験記録」で収録中、音声状態「発話待ち」、Questマイクが起動していることを確認する。すでにマイク起動済みならミュートボタンは押さない。
2. 組立しながら通常の声量で質問・作業説明を発話し、状態が「発話中」に変わることを確認する。作業・音声の自然な同時記録を目的とし、初心者VR／熟練者PCの完全な二者間収録とは区別する。PC側通常通話音声は本収録の同じJSONL時計へ自動統合されていない。
3. `収録を終了…` → `終了して保存` で閉じる。音声保存・ASR待機の完了までPlayを停止しない。
4. `ログのパスをコピー` の `observations.jsonl` 保存場所をユーザーから受け取る。新規run専用フォルダーへ原本を保全し、編集前にSHA256を取得。各WAVのduration/RMS/peak/clipping/VAD/発話ID・音声ハッシュ・時刻・操作/工程の関係、ASR結果有無を診断する。ログで裏付けられない意味・対象を生成しない。
5. Unity Playを通じた人作業・音声の同時収録、PC側熟練者との実際の役割分担、独立注釈による正解評価はそれぞれ別の確認項目として記録する。

## 保存と検証の注意

- 今回の保存点：`C:\Users\acd-pc67\SceneTokenBackups\research-checkpoint-20261130-172600-286459`。最新保存先ポインター：`C:\Users\acd-pc67\SceneTokenBackups\LATEST-vr-scene-token-audio.txt`。

- 既存の多数の未コミット・未追跡変更を保つ。git reset、clean、上書き復元をしない。
- 次のバックアップは `C:\Users\acd-pc67\SceneTokenBackups` にGit bundleとworkspace/fusion ZIPを作り、ハッシュ・ZIP内容を検証する。生収録・Unity Library等の大容量データは原本場所を保ち、保存先を記録する。
- 研究概要は2ページ。PDFは生成確認済み。今回は文書編集と保存であり、テスト追加/実行、実機収録、Quest操作、commit/pushは行っていない。