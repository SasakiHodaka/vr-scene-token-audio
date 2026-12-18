from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from summarize_scene_token_semantics import summarize
from unity_observation_pipeline import encode


class SemanticSummaryTest(unittest.TestCase):
    def test_counts_only_paired_provider_responses_with_identical_protocol(self):
        with TemporaryDirectory() as temp:
            def report(condition, utterance, instruction="fixed", model="model", provider_reply=True):
                return {"provenance": "synthetic", "inputs": {}, "provider_host": "provider",
                        "model_id": model, "model_settings": {"temperature": 0}, "runs": [{
                            "engine": "external_context", "compact_format": "compact/1", "condition": condition,
                            "scores": [{"speaker_id": "learner", "utterance_id": utterance,
                                        "intent_matches": True, "target_outcome": "correct", "model_reason": None,
                                        "satisfies_annotated_root_groups": True, "annotated_root_groups": 2,
                                        "available_annotated_root_groups": 2}],
                            "measured_model_calls": [{"input": {"instruction": instruction, "utterance_id": utterance},
                                                      "response_model": model if provider_reply else None,
                                                      "input_bytes": 100,
                                                      "usage": {"prompt_tokens": 20, "total_time": 0.25}}]}]}

            full, target = "model_full_context", "model_target_context"
            reports = [report(full, "paired"), report(target, "paired"), report(full, "prompt-change"),
                       report(target, "prompt-change", instruction="other"), report(full, "no-provider"),
                       report(target, "no-provider", provider_reply=False)]
            source = Path.cwd() / "Tools" / "same-input.json"
            reports[0]["inputs"] = {str(source.relative_to(Path.cwd())): "hash"}
            reports[1]["inputs"] = {os.fspath(source): "hash"}
            paths = []
            for index, content in enumerate(reports):
                path = Path(temp) / f"result-{index}.json"
                path.write_bytes(encode(content))
                paths.append(path)
            summary = summarize(paths)
            self.assertEqual(summary["excluded"]["missing_or_ambiguous_provider_response"], 1)
            groups = [pair for cohort in summary["cohorts"] for pair in cohort["pairs"]]
            self.assertEqual(sum(group["conditions"][full]["cases"] for group in groups), 1)
            self.assertEqual(sum(len(group["unmatched"]) for group in groups), 3)
            pair = next(group for group in groups if group["conditions"][full]["cases"])
            self.assertEqual(pair["conditions"][target]["provider_response_ms_median"], 250)
