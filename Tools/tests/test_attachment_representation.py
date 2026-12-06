import copy
import unittest

from test_unity_observation_pipeline import records
from attachment_representation import checkpoint, choose, fingerprint, offer, quotes, reconstruct, stamp
from unity_observation_pipeline import Receiver, deliver, encode, produce


class AttachmentRepresentationTests(unittest.TestCase):
    def setUp(self):
        self.packet = produce(records([
            (0, dict(kind="operation", action="attach", object_id="A", target_id="slot")),
            (1, dict(kind="operation", action="detach", object_id="A", target_id="slot")),
            (2, dict(kind="operation", action="attach", object_id="A", target_id="new-slot")),
            (5, dict(kind="session_end")),
        ]), {})
        self.cache = checkpoint(self.receive("W", 4), "A")
        self.target = stamp(self.packet["metadata"], 5, "A")

    def receive(self, contract, at):
        return Receiver(encode(deliver(self.packet, contract, at)))

    def test_independent_audit_does_not_accept_snapshot_or_delta(self):
        candidates = offer(self.receive("F", 5), "A", self.cache["stamp"], "independent")
        plan = choose(quotes(candidates), "independent", fingerprint(self.cache))
        self.assertEqual(plan["method"], "history")
        self.assertEqual(reconstruct(candidates["history"], self.target, "independent")["value"]["target_id"], "new-slot")
        for method in ("snapshot", "delta"):
            self.assertEqual(reconstruct(candidates[method], self.target, "independent", self.cache)["status"], "hold")

    def test_gap_after_base_holds_but_gap_before_base_can_be_replayed_from_cache(self):
        valid = offer(self.receive("R", 5), "A", self.cache["stamp"], "transition")
        self.assertEqual(choose(quotes(valid), "transition", fingerprint(self.cache))["method"], "delta")
        self.assertEqual(reconstruct(valid["delta"], self.target, "transition", self.cache)["status"], "known")
        early = checkpoint(self.receive("W", 2), "A")
        invalid = offer(self.receive("R", 5), "A", early["stamp"], "transition")
        self.assertIsNone(choose(quotes(invalid), "transition", fingerprint(early))["method"])

    def test_stale_cache_and_tampered_root_hold(self):
        candidates = offer(self.receive("F", 5), "A", self.cache["stamp"], "root")
        wrong_base = copy.deepcopy(self.cache)
        wrong_base["cell"]["value"]["target_id"] = "wrong"
        self.assertEqual(reconstruct(candidates["delta"], self.target, "transition", wrong_base)["status"], "hold")
        candidates["snapshot"]["cell"]["value"] = dict(attached=True, target_id="wrong")
        self.assertEqual(reconstruct(candidates["snapshot"], self.target, "root")["reason"], "snapshot-root-mismatch")

    def test_latest_snapshot_can_answer_but_cannot_independently_replay(self):
        receiver = self.receive("W", 5)
        self.assertEqual(choose(quotes(offer(receiver, "A", proof="root")), "root")["method"], "snapshot")
        self.assertIsNone(choose(quotes(offer(receiver, "A", proof="independent")), "independent")["method"])

