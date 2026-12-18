import unittest

from Tools.scene_token_history_sync import HistoryReceiver, make_checkpoint


def event(sequence, part=None, target=None):
    part = part or f"part-{sequence % 3}"
    return {"sequence": sequence, "event_id": f"s/e{sequence}",
            "part_id": part, "target_id": target or f"socket-{sequence % 5}"}


class HistoryReceiverTests(unittest.TestCase):
    def test_reorders_and_deduplicates(self):
        receiver = HistoryReceiver("s")
        self.assertEqual(receiver.receive_delta({"session_id": "s", "event": event(2)}), "buffered")
        self.assertEqual(receiver.receive_delta({"session_id": "s", "event": event(1)}), "applied")
        self.assertEqual(receiver.sequence, 2)
        self.assertEqual(receiver.receive_delta({"session_id": "s", "event": event(2)}), "duplicate")
        self.assertEqual([r["sequence"] for r in receiver.query_order(1, 2)], [1, 2])

    def test_gap_requires_checkpoint_and_old_detail_expires(self):
        receiver = HistoryReceiver("s", tail_limit=2)
        self.assertEqual(receiver.receive_delta({"session_id": "s", "event": event(2)}), "buffered")
        checkpoint = make_checkpoint("s", [event(i) for i in range(1, 5)], tail_limit=2)
        self.assertEqual(receiver.apply_checkpoint(checkpoint), "applied")
        self.assertEqual(receiver.sequence, 4)
        self.assertEqual([r["sequence"] for r in receiver.query_order(3, 4)], [3, 4])
        self.assertIsNone(receiver.query_order(1, 2))

    def test_checkpoint_cannot_cross_session_or_rewind(self):
        receiver = HistoryReceiver("s")
        receiver.apply_checkpoint(make_checkpoint("s", [event(1)]))
        self.assertEqual(receiver.apply_checkpoint(make_checkpoint("s", [])), "stale-checkpoint")
        self.assertEqual(receiver.apply_checkpoint(make_checkpoint("other", [event(1)])), "wrong-session")

    def test_checkpoint_recovers_missing_final_update(self):
        receiver = HistoryReceiver("s", tail_limit=2)
        receiver.receive_delta({"session_id": "s", "event": event(1)})
        self.assertEqual(receiver.apply_checkpoint(make_checkpoint("s", [event(1), event(2), event(3)],
                                                                   tail_limit=2)), "applied")
        self.assertEqual(receiver.sequence, 3)
        self.assertEqual(receiver.state["part-0"], "socket-3")
        self.assertIsNone(receiver.query_order(1, 1))

    def test_noncontiguous_checkpoint_tail_is_rejected(self):
        receiver = HistoryReceiver("s")
        checkpoint = make_checkpoint("s", [event(i) for i in range(1, 4)])
        checkpoint["order_tail"].pop(1)
        self.assertEqual(receiver.apply_checkpoint(checkpoint), "invalid")

    def test_conflicting_duplicate_is_rejected(self):
        receiver = HistoryReceiver("s")
        receiver.receive_delta({"session_id": "s", "event": event(1)})
        self.assertEqual(receiver.receive_delta({"session_id": "s", "event": event(1, target="wrong")}),
                         "stale-conflict")


if __name__ == "__main__":
    unittest.main()
