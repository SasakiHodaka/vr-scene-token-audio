# Scene Token 姿勢支援の統合記録（2026-12-17）

## 実装した接続

`Tools/pc_guidance.py` に `scene-token-assembly-definition/1` の読込とScene Token観測姿勢アダプターを追加した。Sessionフォルダーに `assembly-definition.json` を置くと起動時に検証して読み込む。作業定義には座標系、m単位、部品ローカル取付フレーム、対称Quaternion、許容誤差、目標取付フレーム、工程DAGを保持する。

処理経路は次の通り。

`pc-support/1` の object位置 + 同名Quaternion + 観測時刻/証拠ID
→ 作業定義の frame と mount frame を照合
→ `solve_pose` によるローカル取付基準点の目標姿勢計算
→ 根拠付き姿勢補正を支援候補に格納
→ 熟練者の approve/edit/direct 決定
→ `scene-token-support-delivery/1` の `pose_correction`

座標系不一致、位置/回転の欠落または不正値、位置と姿勢の観測時刻差が100 ms超（浮動小数点誤差1 ns許容）、観測から500 ms超過の場合は数値案内を保留する。保留時も拒否イベントへの一般的な確認案内は出せるが、架空の移動量は出さない。目標取付姿勢は作業定義で明示し、Tokenから観測した値として扱わない。

## 作業定義の形式

Sessionフォルダー内の `assembly-definition.json` の例：

```json
{
  "schema": "scene-token-assembly-definition/1",
  "definition_id": "drone-assembly",
  "version": "1.0.0",
  "frame": "unity_world",
  "unit": "m",
  "parts": [{
    "part": "magnetic-leg", "mount": "leg-socket", "phase": "install-leg",
    "position": [0, 0, 0], "rotation": [0, 0, 0, 1],
    "local_socket": [0, 0, 0], "local_socket_rotation": [0, 0, 0, 1],
    "symmetry": [[0, 0, 0, 1]],
    "position_tolerance_m": 0.005, "rotation_tolerance_deg": 3
  }],
  "steps": [{"phase": "install-leg", "part": "magnetic-leg", "mount": "leg-socket"}],
  "mounts": [{
    "mount": "leg-socket", "position": [0, 0, 0], "rotation": [0, 0, 0, 1],
    "local_socket": [0, 0, 0], "local_socket_rotation": [0, 0, 0, 1],
    "observed_name": null
  }]
}
```

Sessionは作業定義ID/版を統合Tokenのextensionと姿勢補正の根拠IDに載せる。Tokenに異なる定義refが含まれる場合は上書きせず、数値支援を保留する。動的に観測する取付口は `observed_name` を指定し、その位置・姿勢・時刻・根拠IDも必須となる。静的取付口は定義値を利用する。

この例の座標値は形式例であり、実機プロジェクトの校正済み幾何値ではない。Quest/Unityで利用する前に、シーン側の同一座標系・m単位・取付基準点を設定する必要がある。

## 確認したPC出力

統合テスト入力は、`magnetic-leg` の観測原点 `[0.02, 0, 0] m`、identity Quaternion、作業定義上の `leg-socket` 目標原点 `[0, 0, 0] m`、identity姿勢。観測IDは `part-position-1`, `part-rotation-1`。

```json
{
  "status": "available",
  "frame": "simulated_workbench",
  "unit": "m",
  "translation_delta_m": [-0.02, 0.0, 0.0],
  "target_socket_position_m": [0.0, 0.0, 0.0],
  "rotation_delta_xyzw": [0.0, 0.0, 0.0, 1.0],
  "rotation_axis": [0.0, 0.0, 0.0],
  "rotation_angle_deg": 0.0,
  "part_origin_target_m": [0.0, 0.0, 0.0],
  "within_tolerance": false,
  "evidence_ids": ["part-position-1", "part-rotation-1"]
}
```

承認候補文は `magnetic-legをsimulated_workbench座標でX-0.020 m調整し、leg-socketの取付基準点を合わせてください。`。Unity配送データは同じ補正オブジェクトとSupport ID、Token sequence、根拠IDを含み、Unity C#の `PoseCorrection` DTOで受け取る形にした。

この出力は作業定義と合成Tokenを用いた自動統合テスト結果で、Unity/Questでの実測結果ではない。

### 複数軸回転 + ローカル取付点を承認配送したケース

別の開発用 `panel-kit@v2` で、現在姿勢identity、目標socket姿勢 `qx(90°) * qz(60°)`、part local socket `[0.1,0.02,0] m`、target local socket `[0.02,0,0] m` を用いた。支援承認からUnity payloadまで確認した出力：

```json
{
  "translation_delta_m": [-0.322679, -0.400000, -0.179282],
  "part_rotation_target_xyzw": [0.612372, -0.353553, 0.353553, 0.612372],
  "target_socket_position_m": [0.010000, 0.000000, 0.017321],
  "rotation_axis": [0.774597, -0.447214, 0.447214],
  "rotation_angle_deg": 104.477512,
  "within_tolerance": false,
  "evidence_ids": ["panel-pos", "panel-rot", "assembly-definition:panel-kit@v2"]
}
```

テスト上の案内文は「panelをsimulated_workbench座標でX-0.323 m、Y-0.400 m、Z-0.179 m、軸(+0.775, -0.447, +0.447)まわりに+104.5°調整し、slotの取付基準点を合わせてください。」。Unity実行時の姿勢適用・座標校正は未確認。

## 工程DAGの接続進捗

作業定義DAGを観測済みのattachment状態へ投影する `assembly_progress` を追加した。正しいtargetにattached=trueの観測がある場合だけphaseを完了扱いにする。並行工程は同時にreadyになり、前提工程が満たされないphaseは不足prerequisite付きでblockedとなる。取り外し（attached=false）を見た場合は完了状態から外れる。熟練者forecastに表示するが、自動指示にはしない。

PC統合はできたが、既存ドローンTrial/操作生成そのものはまだ固定工程依存である。複数の正しい順序、repeatableな再取付、別シナリオは残作業。

## 検証

- 姿勢アダプター: frame一致、ローカル取付基準点、証拠ID、100 ms時刻整合、鮮度境界をテスト。
- 保留: frame不一致、500 msを超える古い観測、不正Quaternion/必須値欠落。
- 承認経路: grounding → support plan → approve → Unity配送JSONを一つのPCテストで確認。
- 全体Pythonテスト: 573/573成功（59.889秒）。
- Unity Editor/PlayMode、実シーンの座標校正: 未実施。

## 次の作業

1. ドローン工程を新しい定義へ移し、既存工程遷移/forecastがDAGを利用するよう接続。
2. 別の開発用組立シナリオで、Scene Token処理を書き換えず適用できることをテスト。
3. Scene Token 4層の取得・更新・送信・保持契約と、この作業定義参照の仕様を整理。
4. 実Unity環境で座標系とJSON DTOの受け渡しを確認する。
