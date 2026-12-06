import unittest

import test_unity_observation_pipeline  # Adds Tools to the test import path.
from scene_token_learning import context_key, evaluate, train


def episode(session, condition="proposed", **labels):
    token = {"metadata": {"session_id": session, "clock_id": session + "/clock",
                          "execution_mode": "unity_pc_automation", "support_condition": condition},
             "tokens": [{"snapshot": {"state_end": {}}}]}
    return {"session_id": session, "clock_id": token["metadata"]["clock_id"],
            "token": token, "learning_context": context_key(token, "task"),
            "training_annotation": {"labels": labels}}


class LearningTests(unittest.TestCase):
    def test_policy_uses_independent_sessions_and_abstains_outside_training_context(self):
        samples = [episode("one", composition="C3", action="clarify"),
                   episode("two", composition="C3", action="hint")]
        policy = train(samples)
        self.assertEqual(policy["rules"][samples[0]["learning_context"]], {"composition": "C3"})
        result = evaluate(policy, [episode("three", composition="C3", action="hint"),
                                   episode("four", "baseline", composition="C3")])
        self.assertEqual(result["counts"]["composition"], {"correct": 1, "wrong": 0, "abstained": 1})
        self.assertEqual(result["counts"]["action"]["abstained"], 1)
        with self.assertRaisesRegex(ValueError, "overlap"):
            evaluate(policy, samples)
        with self.assertRaisesRegex(ValueError, "two reviewed sessions"):
            train(samples[:1] * 5)

    def test_older_exports_cannot_substitute_later_token_for_decision_context(self):
        rows = [episode("one", composition="C3"), episode("two", composition="C3")]
        for row in rows:
            del row["learning_context"]
        with self.assertRaisesRegex(ValueError, "two reviewed sessions"):
            train(rows)
