# 支援学習とScene Tokenの参考論文

2026-11-16の調査を保存。論文の結果と本研究への適用案を区別する。本研究の効果や新規性をこれらの引用だけで実証済みとは扱わない。

|優先|論文|本研究で検討する点|
|---|---|---|
|1|Verstraete, A., Geurts, E., Wijnants, M. (2025). **Does One-Size Training Fit All? Evaluating Adaptive Learning for VR Assembly Training.** PACM HCI 9(4), EICS010. [著者公開PDF](https://research.edm.uhasselt.be/~mwijnants/pdf/verstraeteEICS25.pdf), [DOI](https://doi.org/10.1145/3734187)|適応的VR組立訓練の直接的な先行研究。36人で適応2方式と非適応方式を比較。習熟度別支援だけを新規性とせず、Tokenの構成・情報量・復元可能性の寄与を整理する。|
|2|Westerfield, G., Mitrovic, A., Billinghurst, M. (2013). **Intelligent Augmented Reality Training for Assembly Tasks.** AIED 2013. [大学リポジトリ](https://ir.canterbury.ac.nz/items/4bbf7a18-668d-4039-8d30-339cf3a2f9ee), [DOI](https://doi.org/10.1007/978-3-642-39112-5_55)|ARと知的学習支援による初心者向け組立訓練。工程知識・初心者状態・助言の役割分担。ARでの結果をVRへそのまま移さない。|
|3|Koedinger, K. R., Aleven, V. (2007). **Exploring the Assistance Dilemma in Experiments with Cognitive Tutors.** Educational Psychology Review 19, 239–264. [出版社](https://link.springer.com/article/10.1007/s10648-007-9049-0)|情報を与える／控えるバランス。作業中の成功だけでなく、次回の自立操作を評価する理論的背景。|
|4|Rosinol, A., Gupta, A., Abate, M., Shi, J., Carlone, L. (2020). **3D Dynamic Scene Graphs: Actionable Spatial Perception with Places, Objects, and Humans.** [著者プレプリント](https://arxiv.org/abs/2002.06289)|物体・場所・人・時空間関係の階層表現。工程状態と履歴を加えたTokenに何を保持するかの比較対象。|
|5|Corbett, A. T., Anderson, J. R. (1994). **Knowledge Tracing: Modeling the Acquisition of Procedural Knowledge.** User Modeling and User-Adapted Interaction 4, 253–278. [出版社](https://link.springer.com/article/10.1007/BF01099821)|実行履歴に基づく習得状態推定。初心者の習熟度推定と支援選択方針を区別する。|
|6|Dudík, M., Langford, J., Li, L. (2011). **Doubly Robust Policy Evaluation and Learning.** ICML 2011. [会議公開PDF](https://icml.cc/2011/papers/554_icmlpaper.pdf)|過去ログによる別方針の評価。将来利用するには支援選択確率や行動の重なり等の条件を確認する。現比較器はこの推定法を実装していない。|
|7|Foerster, J. ほか (2016). **Learning to Communicate with Deep Multi-Agent Reinforcement Learning.** NeurIPS 2016. [会議公開ページ](https://papers.neurips.cc/paper_files/paper/2016/hash/c7635bfd99248a2cdef8249ef7bfbef4-Abstract.html)|協調エージェントの通信方針学習。初心者AI／熟練者AIの将来実験に関連するが、人の技能習得の実証ではない。|
|8|Weng, Z., Qin, Z., Li, G. Y. (2021). **Semantic Communications for Speech Signals.** IEEE ICC 2021. [著者プレプリント（2020投稿）](https://arxiv.org/abs/2012.05369), [DOI](https://doi.org/10.1109/ICC42927.2021.9500590)|音声特徴の学習・伝送・復元。知識IDから録音／TTSを選ぶ現在の経路とは方式を区別する。|

最初は1→3→4の順に読み、近い既存方式・支援の目的・状況表現の貢献を詰める。「どの状況情報を残せば、少ない情報で妥当な支援判断を維持できるか」は今後検証する研究上の問いで、達成済みの主張ではない。
