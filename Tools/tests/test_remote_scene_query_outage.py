import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare_remote_scene_queries import evaluate
from run_research_milestone_comparison import interrupted
from unity_observation_pipeline import load_json, read_observations


class RemoteSceneQueryOutageTest(unittest.TestCase):
    def test_recipient_cache_and_time_boundary_are_respected_during_outage(self):
        fixture = Path(__file__).resolve().parents[2] / "docs/fixtures/unity-observation-v1/panel-holdout"
        workload = interrupted(load_json((fixture / "workload.json").read_bytes()), [
            ("position", True, "A"), ("position", False, "A"), ("orientation", False, "A"),
            ("position", False, "B"), ("new-rail-port", False, "A"), ("new-rail-port", True, "A"),
        ])
        result = evaluate(read_observations(fixture / "observations.jsonl"),
                          load_json((fixture / "config.json").read_bytes()), workload, local_index=True)["results"]
        for mode, variant in result.items():
            _, warm, changed_purpose, other_recipient, missing_update, recovery = variant["answers"]
            self.assertTrue(warm["correct"])
            self.assertEqual(changed_purpose["correct"], mode in {"raw", "full", "local_sqlite"})
            for answer in (other_recipient, missing_update):
                self.assertEqual(answer["actual"]["reason"], "network-unavailable")
            self.assertTrue(recovery["correct"])
            self.assertTrue(all(answer["exchanges"] == 0 for answer in variant["answers"] if not answer["connected"]))
