import unittest
from pathlib import Path
import sys

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
from compare_scene_token_ai_representations import CONDITIONS, project
from integrated_scenario_matrix import default_data


class RepresentationProjectionTests(unittest.TestCase):
    def setUp(self):
        self.cases, _ = default_data()
        self.by_id = {row["case_id"]: row for row in self.cases}

    def test_r1_does_not_leak_labels_or_conditions(self):
        projected = project(self.by_id["S03"], CONDITIONS[0])
        self.assertNotIn("work_conditions", projected)
        encoded = str(projected)
        self.assertNotIn("S03", encoded)
        self.assertNotIn("query", encoded)
        self.assertNotIn("target_positions_m", encoded)

    def test_r2_exposes_conditions_but_not_derived_deltas(self):
        projected = project(self.by_id["S03"], CONDITIONS[1])
        self.assertIn("target_positions_m", projected["work_conditions"]["target_pose_conditions"])
        self.assertEqual(projected["work_conditions"]["tolerance_m"], 0.01)
        self.assertNotIn("part_id", projected["work_conditions"])
        self.assertNotIn("derived_relations", projected)

    def test_r3_calculates_delta_from_observed_pose_and_condition(self):
        projected = project(self.by_id["S03"], CONDITIONS[2])
        self.assertEqual(projected["derived_relations"]["position_delta_m"]["magnetic-leg"], [0.06, 0.0, 0.0])

    def test_r4_adds_only_explicit_rule_facts(self):
        projected = project(self.by_id["S10"], CONDITIONS[3])
        self.assertTrue(projected["rule_facts_from_explicit_observations"]["target_ambiguity_observed"])
        self.assertNotIn("S10", str(projected))
        self.assertEqual(projected["allowed_target_ids"], ["panel-A", "panel-B"])


if __name__ == "__main__":
    unittest.main()
