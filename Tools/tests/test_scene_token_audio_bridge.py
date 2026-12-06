import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from make_audio_bridge_fixture import fixture
from scene_token_audio_bridge import AudioReceiver, generate
from offline_scene_token import encode, load_json


class AudioBridgeTests(unittest.TestCase):
    def receiver(self, source=None):
        s = source or fixture()
        return AudioReceiver(generate(s["document"], s["catalog"], s["relations"]))

    def test_start_end_missing_recovery_expiry(self):
        receiver = self.receiver()
        frames = [receiver.restore("A", "B", t) for t in range(8)]
        self.assertEqual([False, True, True, False, True, True, False, False], [f["known"] for f in frames])
        self.assertTrue(frames[1]["speaking"] and frames[1]["relevant"])
        self.assertFalse(frames[2]["speaking"])
        self.assertFalse(frames[3]["occlusionKnown"])
        self.assertEqual(1, frames[4]["occlusion"])
        self.assertEqual(6, frames[4]["distance"])

    def test_no_relation_or_token_state_means_no_control(self):
        s = fixture(); s["relations"] = []
        self.assertFalse(self.receiver(s).restore("A", "B", 1)["known"])
        s = fixture()
        s["document"]["events"] = [e for e in s["document"]["events"] if e["domain"] != "process"]
        self.assertFalse(self.receiver(s).restore("A", "B", 1)["known"])

    def test_semantics_come_from_restored_token_not_expected_answers(self):
        s = fixture(); s["catalog"]["requires"] = []
        f = self.receiver(s).restore("A", "B", 1)
        self.assertTrue(f["known"]); self.assertFalse(f["relevant"])
        s = fixture(); s["document"]["events"][2]["facts"]["occlusion"] = 0
        self.assertEqual(0, self.receiver(s).restore("A", "B", 1)["occlusion"])

    def test_freshness_and_unknown_speech(self):
        self.assertFalse(self.receiver().restore("A", "B", 3.5, .5)["known"])
        s = fixture(); s["document"]["events"][3]["facts"]["speaking"] = None
        self.assertFalse(self.receiver(s).restore("A", "B", 1)["known"])

    def test_window_availability_no_future_leakage(self):
        self.assertFalse(self.receiver().restore("A", "B", .99)["known"])
        self.assertTrue(self.receiver().restore("A", "B", 1)["speaking"])

    def test_future_evidence_wrong_route_and_duplicate_relation(self):
        s = fixture(); s["relations"][0]["evidence_id"] = "e11"
        with self.assertRaises(ValueError): self.receiver(s)
        self.assertFalse(self.receiver().restore("A", "C", 1)["known"])
        s = fixture(); s["relations"].append(copy.deepcopy(s["relations"][0]))
        with self.assertRaises(ValueError): self.receiver(s)

    def test_corrupt_state_rejected_by_context_receiver(self):
        s = fixture(); p = load_json(generate(s["document"], s["catalog"], s["relations"]))
        p["context"]["tokens"][1]["state_end"] = {}
        with self.assertRaises(ValueError): AudioReceiver(encode(p))

    def test_relation_ambiguity_is_not_guessed(self):
        s = fixture(); r = copy.deepcopy(s["relations"][0]); r["id"] = "another"
        s["relations"].append(r)
        self.assertFalse(self.receiver(s).restore("A", "B", 1)["known"])


if __name__ == "__main__": unittest.main()
