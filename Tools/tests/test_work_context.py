import unittest

from evaluate_work_token_profile import evaluate
from scene_token_work_context import project_context, restore
from test_unity_observation_pipeline import records
from unity_observation_pipeline import Receiver, deliver, encode, produce


class WorkContextTests(unittest.TestCase):
    def setUp(self):
        self.rows = records([
            (0, {"kind": "session_start"}),
            (1, {"kind": "process", "process_id": "step", "process_state": "started"}),
            (1, {"kind": "pose", "object_id": "part", "has_position": True,
                 "position": {"x": 1, "y": 0, "z": 2}}),
            (1, {"kind": "pose", "object_id": "socket", "has_position": True,
                 "position": {"x": 2, "y": 0, "z": 3}}),
            (2, {"kind": "operation", "action": "attach", "object_id": "part", "target_id": "socket"}),
            (3, {"kind": "relation", "action": "add", "relation_id": "link",
                 "relation_kind": "uses_part", "subject_id": "step", "target_id": "part"}),
            (3, {"kind": "relation", "action": "add", "relation_id": "other-part",
                 "relation_kind": "uses_part", "subject_id": "step", "target_id": "spare"}),
            (4, {"kind": "native", "action": "unattached_snapshot", "source": "sdk_connection_snapshot",
                 "object_id": "part"}),
            (5, {"kind": "native", "action": "attached_snapshot", "source": "sdk_connection_snapshot",
                 "object_id": "part", "target_id": "other"}),
            (6, {"kind": "operation", "action": "attach", "object_id": "part", "target_id": "other"}),
            (7, {"kind": "relation", "action": "retract", "relation_id": "link"}),
            (8, {"kind": "session_end"}),
        ])
        self.packet = produce(self.rows, {})

    def test_explicit_membership_and_scoped_projection(self):
        for boundary in (3, 5, 6, 7):
            for contract in ("F", "W", "R"):
                original = deliver(self.packet, contract, boundary)
                selected = project_context(original, "step", "part")
                answer = restore(Receiver(encode(original)), "step", "part")
                self.assertEqual(restore(Receiver(encode(selected)), "step", "part"), answer)
                self.assertLess(len(encode(selected)), len(encode(original)))
        answer = restore(Receiver(encode(deliver(self.packet, "W", 3))), "step", "part")
        self.assertEqual(answer["evidence_ids"], ["unit/5"])
        self.assertEqual(answer["observations"]["target_position"]["evidence_ids"], ["unit/3"])
        self.assertEqual(answer["observations"]["last_operation"]["value"], "attach")
        self.assertEqual(answer["observations"]["process"]["value"], "started")

    def test_unlinked_and_retracted_keep_part_facts_without_attributing_operation(self):
        for boundary in (2, 7):
            answer = restore(Receiver(encode(deliver(self.packet, "W", boundary))), "step", "part")
            self.assertEqual(answer["status"], "hold")
            self.assertNotIn("process", answer["observations"])
            self.assertEqual(answer["observations"]["last_operation"]["value"], "attach")

    def test_conflict_retains_all_reports_through_repeated_snapshots(self):
        answer = restore(Receiver(encode(deliver(self.packet, "W", 5))), "step", "part")
        connection = answer["observations"]["connection"]
        self.assertEqual(connection["reason"], "observations-conflict")
        self.assertEqual(set(connection["evidence_ids"]), {"unit/4", "unit/7", "unit/8"})
        answer = restore(Receiver(encode(deliver(self.packet, "W", 6))), "step", "part")
        self.assertEqual(answer["observations"]["connection"]["value"]["target_id"], "other")

    def test_mixed_connection_reference_evaluation(self):
        selected = self.rows[:9] + [{**self.rows[-1], "sequence": 10}]
        report = evaluate(selected)
        self.assertEqual(len(report["work_links"]), 2)
        for link in report["work_links"]:
            self.assertTrue(link["membership_correct"])
            self.assertTrue(link["same_as_work_snapshot"])
            self.assertEqual(link["answer"]["status"], "known")
        cases = [row for row in report["rows"] if row["question"] == "connection"
                 and row["profile"] == "work-profile"]
        self.assertEqual(len(cases), 3)
        for row in cases:
            self.assertEqual(row["score"], "expected-hold")
            self.assertEqual(set(row["expected_ids"]), {"unit/4", "unit/7", "unit/8"})

    def test_two_point_snapshots_are_not_one_contradictory_connection(self):
        packet = produce(records([
            (0, {"kind": "session_start"}),
            (1, {"kind": "native", "source": "attachment_point", "action": "attachment_snapshot",
                 "object_id": "tray", "target_id": "flag-one", "evidence_note": "actor=unknown;point=left;detail=source"}),
            (1, {"kind": "native", "source": "attachment_point", "action": "attachment_snapshot",
                 "object_id": "tray", "target_id": "flag-two", "evidence_note": "point=right"}),
            (2, {"kind": "session_end"}),
        ]), {})
        projected = project_context(deliver(packet, "W", 2), "step", "tray")
        observations = restore(Receiver(encode(projected)), "step", "tray")["observations"]
        self.assertEqual(observations["connection"]["reason"], "multiple-observed-attachment-points")
        self.assertEqual(observations["observed_point:left"]["value"]["target_id"], "flag-one")
        self.assertEqual(observations["observed_point:right"]["value"]["target_id"], "flag-two")
