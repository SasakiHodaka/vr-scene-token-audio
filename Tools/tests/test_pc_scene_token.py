import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pc_support_loop as loop
from pc_scene_token import scene_token_view


class SceneTokenViews(unittest.TestCase):
    def test_forecast_cannot_change_observation_or_fact(self):
        trial = loop.study.Trial("separation")
        token = loop.capture(trial.observations)
        before = scene_token_view(token)
        fact = loop.facts(token)
        token["forecast"] = {"next_action": "attach", "event": {"action": "attachment_rejected"}}
        token["unrecognized_model_output"] = {"valid": False}
        after = scene_token_view(token)
        self.assertEqual(before["observation"], after["observation"])
        self.assertEqual(fact, loop.facts(token))
        self.assertEqual(after["inference"]["forecast"], token["forecast"])
        after["observation"]["event"]["kind"] = "changed"
        after["inference"]["forecast"]["next_action"] = "changed"
        self.assertNotEqual(token["event"]["kind"], "changed")
        self.assertEqual(token["forecast"]["next_action"], "attach")

    def test_rejects_unknown_schema(self):
        with self.assertRaises(ValueError):
            scene_token_view({"schema": "other"})


if __name__ == "__main__":
    unittest.main()
