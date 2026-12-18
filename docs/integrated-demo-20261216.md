# PC integrated collaboration demo — 2026-12-16

## Executed path

```text
Learner browser (synthetic PC workbench)
  grab magnetic-leg → rotate → wrong board-slot mount → utterance
             ↓ observation → integrated Scene Token
Independent receiver → state restore → interpretation → Qwen3 candidate check
             ↓ safe rule fallback (Qwen repeated utterance)
Expert browser → evidence inspection → approve
             ↓ approved hint
Learner browser receives hint → mount leg-socket
             ↓ next integrated update
Token records support decision and observed attachment result
```

This is an automated PC simulation with two browser tabs and an independent Python receiver. It is not a human study, Unity runtime, Quest, two-device network run, or real speech test.

## Actual AI input and output

The local model recorded as `qwen3:4b` received the utterance, resolved part, and observed rejection context:

```json
{
  "utterance": "これが入らない",
  "part": "脚",
  "attached": null,
  "observed_failure": {
    "part": "magnetic-leg",
    "target_id": "board-slot",
    "event_id": "88ad390b29bd4878b5cd61440ed7c05e/14"
  }
}
```

The model returned the learner utterance unchanged (`これが入らない`). Grounding validation rejected it (`repeated_learner_utterance`); it was not presented as an AI-authored candidate. The logged model time was 0.32 s (wrapper elapsed 336.08 ms; 201 input tokens, 14 output tokens).

The receiver then generated a grounded rule fallback from the observed held part and rejection:

> 脚のboard-slotへの取付拒否を確認しました。位置と向きのどちらを確認しますか？

Evidence IDs: utterance `88ad390b29bd4878b5cd61440ed7c05e/17`, grab `88ad390b29bd4878b5cd61440ed7c05e/11`, rejection `88ad390b29bd4878b5cd61440ed7c05e/14`. The expert browser displayed the source (`rule-fallback`) and evidence IDs, enabled approval, and recorded the approval. The learner browser then displayed the approved text.

## Actual post-support receiver projection

The following excerpt was read from `/state` after the learner mounted the part. It is the receiver's actual restored projection, not a hand-authored example:

```json
{
  "sequence": 21,
  "support": {
    "status": "observed",
    "value": {
      "support_id": "cac65320d8d645efa54e1af6c99333a9",
      "target_part": "magnetic-leg",
      "decision": "approve",
      "approved_sequence": 17,
      "result": "attached_after_approval",
      "result_event_id": "88ad390b29bd4878b5cd61440ed7c05e/19",
      "causal_effect": "not_established"
    }
  },
  "attachment": {
    "magnetic-leg": {"attached": true, "target_id": "leg-socket"}
  }
}
```

The record establishes that the attachment was observed after approval; it does not claim the hint caused success. Support evidence, decision, result event, and sequence are carried in the integrated Token support layer on the next observation. The learner hint screen is captured in `integrated-demo-learner-20261216.png`; the expert candidate and evidence display is `integrated-demo-expert-candidate-20261216.png`.

![Expert browser showing the received state, candidate source, evidence IDs and approval control](integrated-demo-expert-candidate-20261216.png)

![Learner browser showing the received state and approved hint](integrated-demo-learner-20261216.png)

## Implementation notes

- `Tools/pc_live_context.py`: rule fallback now mentions a rejection and target only when the Token contains a matching rejection for the resolved part; it asks a clarification and does not infer the rejection cause.
- `Tools/pc_support_loop.py`: retains the model trace and fallback origin in the event log; attaches matching rejection evidence to the candidate; stores expert decision and later observed result in `situation_dependent.support` and transmits it with the next Token.
- `Tools/pc_support_loop.html`: shows candidate origin and evidence IDs to the expert before approval.
- `Tools/tests/test_pc_support_loop.py`: exercises repeated-output rejection, evidence-grounded fallback, expert approval, post-approval attachment, and integrated support outcome.

Key decision:

```python
ai_trace = context.compose_with_trace(fact)
draft = ai_trace["text"]
if not draft:
    draft = context.rule(fact)
    candidate_origin = "rule-fallback"
```

The raw rejected AI output remains in the inference log. The rule fallback remains visibly distinct from local-AI output.

## Verification

- Browser flow executed: grab → rotate → rejected mount → utterance → rule fallback shown → expert approval → learner hint shown → correct socket mount.
- The receiver's final projection was independently queried over HTTP and showed sequence 21, approved support, the attachment event, and `attached=true` for `leg-socket`.
- Targeted regression tests passed; the full Python suite passed **500/500** (`python -X utf8 -m unittest discover -s Tools/tests`).
- AI result in this run: attempted and safely rejected; fallback succeeded. AI-generated support text was not validated as useful.
- Human acceptability, causal support effect, real microphone/ASR, Unity rendering, Quest, and remote network behavior remain unverified.

Run artifact: `SceneTokenLogs/pc-loop-20261216-205306-763092/events.jsonl` and `observations.jsonl`.
