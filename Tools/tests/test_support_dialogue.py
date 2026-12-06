import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare_support_dialogue import choose


class SupportDialogueTests(unittest.TestCase):
    def test_adding_work_state_does_not_hide_an_uncontradicted_expert_report(self):
        speech = {"learner": "次の操作に迷っています。", "expert": "前提が未完了です。"}
        self.assertEqual(choose({"speech": speech}, "practice", "verifying", "evidence_first")[0], "hint")
        data = {"speech": speech, "work": {"error": True, "prerequisite_complete": False}}
        self.assertEqual(choose(data, "practice", "verifying", "evidence_first", revised=False)[0], "question")
        self.assertEqual(choose(data, "practice", "verifying", "evidence_first")[0], "hint")
        data["work"]["prerequisite_complete"] = True
        self.assertEqual(choose(data, "practice", "verifying", "evidence_first")[0], "question")
