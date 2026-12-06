import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_support_context_simulation import choose, trial


class SupportContextSimulationTests(unittest.TestCase):
    def test_history_can_matter_when_policy_distinguishes_repeated_errors(self):
        data = {"work": {"error": True}, "relations": {}, "trend": {"prior_errors": 2}}
        self.assertEqual(choose(data, "adaptive", "direct", 3)[0], "hint")
        self.assertEqual(choose(data, "trend_escalation", "direct", 3)[0], "question")
        del data["trend"]
        self.assertEqual(choose(data, "trend_escalation", "direct", 3)[0], "hint")

    def run_trial(self, profile, missing=False):
        return list(trial(4, "misses_prerequisite", "direct", "motor", profile, "adaptive", missing, 1))

    def test_same_information_formats_have_identical_behaviour(self):
        ignored = {"profile", "processing_us", "bytes", "payload"}
        def behaviour(profile):
            return [{key: value for key, value in row.items() if key not in ignored}
                    for row in self.run_trial(profile)]

        self.assertEqual(behaviour("C5"), behaviour("raw_log"))
        self.assertEqual(behaviour("C5"), behaviour("indexed_log"))

    def test_missing_relation_prevents_direct_answers_and_assessment_is_unassisted(self):
        rows = self.run_trial("C5", missing=True)
        self.assertTrue(any(row["reason"] == "confirm_context" for row in rows))
        self.assertTrue(all(row["action"] in {"watch", "question"} for row in rows))
        self.assertTrue(all(row["action"] == "watch" for row in rows if row["stage"] != "practice"))
        self.assertTrue(all(row["target_correct"] == 0 for row in rows))
