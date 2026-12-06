import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fusion_persona_bridge import expert_view, novice_view, prepare_step
from run_persona_workbench_simulation import simulate
from unity_observation_pipeline import deliver, produce


class FusionPersonaBridgeTest(unittest.TestCase):
    def test_step_interface_only_accepts_approved_steps_without_prerequisites(self):
        step = {"id": "leg", "sourceTag": "leg-tag", "targetTag": "socket-tag", "dependsOn": []}
        plan = {"schemaVersion": "unity-assembly-plan/1.0", "planId": "assembly", "steps": [step]}
        self.assertEqual(prepare_step(plan, "leg")["steps"], [step])
        with self.assertRaises(ValueError):
            prepare_step(plan, "other")
        step["dependsOn"].append("earlier-step")
        with self.assertRaises(ValueError):
            prepare_step(plan, "leg")

    def test_novice_view_filters_position_by_distance_and_direction(self):
        records = [
            {"kind": "pose", "known": True, "has_position": True, "actor_id": "novice",
             "position": dict(x=0, y=0, z=0)},
            *[{"kind": "pose", "known": True, "has_position": True, "object_id": part,
               "position": dict(x=0, y=0, z=distance), "event_id": part}
              for part, distance in (("near", 1), ("behind", -1), ("far", 3))],
        ]
        view = novice_view(records, "novice", [0, 0, 1], 2, 90)
        self.assertEqual([part["part_id"] for part in view["visible_parts"]], ["near"])
        view = novice_view([*records, {"kind": "gap"}], "novice", [0, 0, 1], 2, 90)
        self.assertFalse(view["head_observed"])
        self.assertEqual(view["visible_parts"], [])

    def test_expert_view_is_limited_by_received_history(self):
        records, _ = simulate(1, "novice", "hint")
        packet = produce(records, {})
        index = len(packet["tokens"]) - 1
        queries = [{"kind": "history"}]
        full, = expert_view(deliver(packet, "F", index), queries)
        latest, = expert_view(deliver(packet, "W", index), queries)
        self.assertEqual(full["answer"]["status"], "known")
        self.assertEqual(latest["answer"]["status"], "unavailable")
