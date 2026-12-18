# Integrated Scene Token layer probe v1

This is a single author-created synthetic development case: the learner holds `magnetic-leg`, receives an attachment rejection at `board-slot`, and says 「これが入らない」. `input/source.json` is retained for the A (`pc-support/1`) baseline and sender-side detail archive. B–F use integrated-token inputs; gold judgments are separated in `answers/answers.json` and read only after predictions are generated.

Run from the repository root:

```powershell
python -B Tools/compare_integrated_token_layers.py `
  docs/fixtures/integrated-layer-probe-v1/input/source.json `
  docs/fixtures/integrated-layer-probe-v1/input/integrated.json `
  docs/fixtures/integrated-layer-probe-v1/answers/answers.json `
  docs/fixtures/integrated-layer-probe-v1/results/run-next
```

The authoritative saved result is `results/run-7/report.json`: a one-case development probe, not an independent evaluation. A and D recover the target and level-2 candidate with all three evidence IDs. B and C appropriately abstain because this scenario's separate gold file declares those layers insufficient. E exercises an explicit, identity-correlated detail request/response against the retained sender-side fixture archive; F sends a self-contained integrated Token with all fixture observations available at that timestamp. E/F are offline protocol simulations, not HTTP or separate-process detail transport. Their information does not improve this particular decision over D; the extra bytes quantify the cost of making the details available. Processing times are medians from 40 in-process repetitions on one workstation; they exclude transport and E's request/response I/O.

`results/run-3/ai-comparison.json` records a local Qwen 3 4B attempt on the same token-derived fact. The model repeated the learner utterance, so the grounding/format gate rejected it and no AI candidate was issued. The deterministic candidate remains an unapproved rule baseline. Neither result demonstrates human support effectiveness.
