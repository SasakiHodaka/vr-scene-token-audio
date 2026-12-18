import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import expert_replay_3d as replay


class ReplayTests(unittest.TestCase):
    def setUp(self):
        pos = dict(x=1, y=2, z=-3)
        self.root = dict(kind="pose", known=True, object_id="part", position=pos,
                         coordinate_frame="unity_world", source="sample", has_position=True)
        self.cell = dict(value=pos, observed_at_s=0, evidence_id="e")
        self.frame = dict(metadata=dict(at_s=1, coordinate_frame="unity_world",
                                       evidence={"e": self.root}, observation_gap=False),
                          events=[], state=dict(entities={'["object","part","position"]': self.cell},
                                                processes={}))

    def test_last_observed_value(self):
        self.assertEqual(replay.project(self.frame)["points"], [
            dict(domain="object", name="part", xyz=[1, 2, -3], id="e", source="sample", time=0)])

    def test_ambiguous_and_expired_positions_hidden(self):
        for name, value in [("observation_status", "conflict"), ("valid_until_s", 1),
                            ("value", dict(x=3, y=4, z=0))]:
            old = self.cell.copy()
            self.cell[name] = value
            self.assertFalse(replay.project(self.frame)["points"])
            self.cell.clear()
            self.cell.update(old)

    def test_invalid_pose_hidden(self):
        for name, value in [("object_id", "other"), ("has_position", False), ("known", False),
                            ("coordinate_frame", "xr_tracking_origin")]:
            old = self.root[name]
            self.root[name] = value
            self.assertEqual(replay.project(self.frame)["withheld"], 1)
            self.root[name] = old

    def test_reject_partial_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "partial.jsonl"
            log.write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                replay.prepare(log)

    def test_embedded_script_cannot_escape(self):
        payload = dict(mode="</script><script>x</script>")
        html = replay.render(payload)
        self.assertNotIn(payload["mode"], html)
        data = html.split('id="input">')[1].split("</script>")[0]
        self.assertEqual(json.loads(data), payload)

    def test_ai_only_selects_visible_operation(self):
        from unittest.mock import patch
        import local_agent_team
        event = dict(kind="operation",seq=4,known=True,detail="attach")
        frames = [dict(events=[event],gap=True),dict(events=[event],gap=False)]
        with patch.object(local_agent_team,"doctor",return_value={local_agent_team.REVIEWER:"model"}), patch.object(
                local_agent_team,"ask",return_value=dict(answer=dict(sequence="4"),input_tokens=1,
                                                        output_tokens=1,cached=False)) as ask:
            replay.suggest(dict(frames=frames))
            self.assertEqual(ask.call_count,1)
            self.assertNotIn("review_seq",frames[0])
            self.assertEqual(frames[1]["review_seq"],"4")
            ask.return_value={"answer":{"sequence":"99"}}
            with self.assertRaises(ValueError):
                replay.suggest(dict(frames=frames))
