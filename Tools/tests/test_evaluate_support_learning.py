import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluate_support_learning import compare


def attempt(name, mode=0, outcome=1, split=2):
    return dict(schemaVersion=1, attemptId=name, trialId=name, learnerId="learner", sessionId=name,
                processId="frame", taskVersion="task-v1", tokenSchemaVersion="token-v1",
                beforeTokenId="before", afterTokenId="after", outcomeSource="test-observer",
                endedUtc="2026-11-16T00:00:00Z", level=1, synthetic=True, split=split,
                outcome=outcome, mode=mode, policyVersion="fixed-v1" if mode == 0 else "history-rule-v1",
                durationSeconds=10, retries=0, expertQuestions=0, support=[], historyEvidenceIds=[])


class SupportLearningEvaluationTests(unittest.TestCase):
    def test_comparison_excludes_training_and_does_not_authorize_adoption(self):
        training = attempt("train", split=0, outcome=2)
        baseline = attempt("fixed", outcome=2)
        adaptive = attempt("adaptive", mode=1)
        report = compare([training, baseline, adaptive], 2, True, "history-rule-v1")
        self.assertEqual(1, len(report["strata"]))
        self.assertEqual(1, report["strata"][0]["independent_success_rate_difference"])
        self.assertFalse(report["adoptionEligible"])

    def test_unknown_and_absent_arm_are_not_success(self):
        report = compare([attempt("unknown", mode=1, outcome=0)], 2, True, "history-rule-v1")
        row = report["strata"][0]
        self.assertIsNone(row["adaptive"]["success_rate"])
        self.assertEqual(1, row["adaptive"]["undetermined"])
        self.assertIsNone(row["independent_success_rate_difference"])

    def test_unfinished_attempt_counts_as_unknown_but_completed_checkpoint_is_not_double_counted(self):
        unfinished = attempt("unfinished", mode=1, outcome=0)
        unfinished["endedUtc"] = ""
        report = compare([unfinished], 2, True, "history-rule-v1")
        self.assertEqual(1, report["strata"][0]["adaptive"]["undetermined"])
        completed = attempt("completed", mode=1)
        checkpoint = copy.deepcopy(completed)
        checkpoint.update(attemptId="completed-begin", endedUtc="", outcome=0)
        report = compare([checkpoint, completed], 2, True, "history-rule-v1")
        self.assertEqual(1, report["strata"][0]["adaptive"]["attempts"])

    def test_assisted_success_is_not_independent(self):
        row = attempt("assisted", mode=1)
        row["support"] = [dict(action=1, subtitlePresented=True, audioQueued=False)]
        metrics = compare([row], 2, True, "history-rule-v1")["strata"][0]["adaptive"]
        self.assertEqual(1, metrics["success_rate"])
        self.assertEqual(0, metrics["independent_success_rate"])

    def test_rejects_evaluation_or_future_evidence(self):
        heldout = attempt("heldout")
        candidate = attempt("candidate", mode=1)
        candidate["historyEvidenceIds"] = ["heldout"]
        with self.assertRaisesRegex(ValueError, "leakage"):
            compare([heldout, candidate], 2, True, "history-rule-v1")
        heldout["split"] = 0
        with self.assertRaisesRegex(ValueError, "future"):
            compare([candidate, heldout], 2, True, "history-rule-v1")

    def test_separates_humans_and_synthetic_and_task_versions(self):
        fixed, adaptive = attempt("fixed"), attempt("adaptive", mode=1)
        adaptive["taskVersion"] = "task-v2"
        human = attempt("human"); human["synthetic"] = False
        report = compare([fixed, adaptive, human], 2, True, "history-rule-v1")
        self.assertEqual(2, len(report["strata"]))
        self.assertTrue(all(not row["both_arms_present"] for row in report["strata"]))

    def test_rejects_session_split_contamination_and_bad_numbers(self):
        training, evaluation = attempt("train", split=0), attempt("eval")
        evaluation["sessionId"] = "train"
        with self.assertRaisesRegex(ValueError, "session"):
            compare([training, evaluation], 2, True, "history-rule-v1")
        broken = copy.deepcopy(evaluation); broken["durationSeconds"] = float("nan")
        with self.assertRaisesRegex(ValueError, "durationSeconds"):
            compare([broken], 2, True, "history-rule-v1")

    def test_boolean_outcome_and_fractional_counts_are_rejected(self):
        row = attempt("bad")
        row["outcome"] = True
        with self.assertRaises(ValueError):
            compare([row], 2, True, "history-rule-v1")
        row["outcome"] = 1
        row["retries"] = 0.5
        with self.assertRaisesRegex(ValueError, "integers"):
            compare([row], 2, True, "history-rule-v1")


if __name__ == "__main__":
    unittest.main()
