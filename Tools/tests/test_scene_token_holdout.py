import json
from pathlib import Path
import sys
import unittest

TOOLS=Path(__file__).resolve().parents[1]
ROOT=TOOLS.parent
sys.path.insert(0,str(TOOLS))
from integrated_scenario_matrix import evaluate

FIXTURE=ROOT/"docs/fixtures/integrated-scene-scenarios-holdout-v3"


class SyntheticHoldoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases=json.loads((FIXTURE/"cases.json").read_text(encoding="utf-8"))
        cls.answers=json.loads((FIXTURE/"answers.json").read_text(encoding="utf-8"))
        cls.result=json.loads((FIXTURE/"results/run-1.json").read_text(encoding="utf-8"))

    def test_sixty_cases_cover_each_scene_type_five_times(self):
        self.assertEqual(len(self.cases["cases"]),60)
        counts={}
        for row in self.cases["cases"]:
            key=row["scenario"].split("_holdout_")[0]
            counts[key]=counts.get(key,0)+1
        self.assertEqual(set(counts.values()),{5})
        self.assertNotIn("answers",self.cases)

    def test_evaluation_separates_correct_answers_from_safe_abstention(self):
        summary=evaluate(self.cases["cases"],self.answers,repeats=3)
        self.assertEqual(summary["F_all_observations"]["appropriate_fundamental_abstention"],5)
        self.assertEqual(summary["B_base"]["appropriate_information_limited_abstention"],45)
        self.assertEqual(summary["E_on_demand"]["detail_requests"],5)
        self.assertEqual(summary["E_on_demand"]["unwarranted_assertion"],0)
        self.assertEqual(self.result["status"],"author_created_synthetic_holdout_v3_not_third_party_independent")


if __name__=="__main__":
    unittest.main()
