import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_unity_observation_pipeline import records
from compare_compound_judgment import compare, workload
from scene_token_judgment import execute
from unity_observation_pipeline import Receiver, deliver, encode, produce


def fixture():
    op = lambda action, part, target=None: dict(kind="operation", action=action, object_id=part,
                                                actor_id="learner", target_id=target)
    relation = lambda rid, kind, source, target: dict(kind="relation", action="add", relation_id=rid,
                                                     relation_kind=kind, subject_id=source, target_id=target)
    observations = records([
        (0, dict(kind="session_start")),
        (0, op("detach", "B", "slot-B")),
        (0, op("attach", "A", "slot-A")),
        (1, op("detach", "A", "slot-A")),
        (2, op("attach", "A", "slot-A")),
        (2, dict(kind="process", process_id="phase", process_state="started")),
        (2, relation("part", "refers_to_part", "speech", "A")),
        (2, relation("phase", "refers_to", "speech", "phase")),
        (2, op("grab", "A")),
        (2, dict(kind="speech", action="start", actor_id="learner", utterance_id="speech")),
        (3, op("release", "A")),
        (3, dict(kind="speech", action="end", actor_id="learner", utterance_id="speech")),
        (3, dict(kind="process", process_id="phase", process_state="completed")),
        (4, dict(kind="session_end")),
    ])
    catalog = {"complete": True, "parts": {"A": {"target_id": "slot-A"}, "B": {"target_id": "slot-B"}}}
    expected = [
        (["A"], ["unit/4"], False),
        ({"attached": True, "target_id": "slot-A", "correct_target": True}, ["unit/4"], False),
        ([{"object_id": "A", "detach_id": "unit/3", "attach_id": "unit/4",
           "previous_target_id": "slot-A", "target_id": "slot-A"}], ["unit/3", "unit/4"], True),
        (["B"], ["unit/1"], False),
        ("A", ["unit/6", "unit/9"], False),
        ("phase", ["unit/7", "unit/9"], False),
        ({"operations": [{"event_id": "unit/8", "action": "grab", "at_s": 2}],
          "process_at_speech": "started"}, ["unit/5", "unit/8", "unit/9"], True),
        ([{"event_id": "unit/10", "action": "release", "at_s": 3}], ["unit/9", "unit/10"], True),
    ]
    cases = []
    for i, (value, roots, full) in enumerate(expected, 7):
        label = {"value": value, "roots": roots}
        cases.append({"id": f"Q{i}", "at": 4, "request": {"q": f"Q{i}", "part": "A", "utterance": "speech",
                       "actor": "learner", "instruction_event": "unit/9"},
                     "expected": {"F": label, "W": {} if full else label, "R": {} if full else label}})
    return observations, {"provenance": "author-scripted-synthetic", "catalog": catalog, "cases": cases}


class CompoundJudgmentTests(unittest.TestCase):
    def test_five_baselines_equal_on_supported_judgments(self):
        observations, labels = fixture()
        packet = produce(observations, {})
        rows = compare(packet, labels)
        self.assertEqual(len(rows), 120)
        self.assertFalse([r for r in rows if r["status"] == "wrong"])
        for mode in ("fixed", "dynamic", "purpose"):
            selected = [r for r in rows if r["mode"] == mode]
            self.assertEqual(sum(r["status"] == "correct" for r in selected), 18)
        sizes = workload(packet, labels)
        self.assertEqual(len({r["batch_bytes"] for r in sizes}), 1)
        self.assertLess(sizes[0]["cached_bytes"], sizes[-1]["cached_bytes"])

    def test_missing_scope_conflict_and_wrong_socket(self):
        observations, labels = fixture()
        observations[-1].update(kind="operation", action="attach", object_id="A", target_id="wrong")
        packet = produce(observations, {})
        receiver = Receiver(encode(deliver(packet, "W", 4)))
        request = dict(q="Q8", coverage="latest", part="A", catalog=labels["catalog"])
        self.assertFalse(execute(receiver, request)[1]["value"]["correct_target"])
        self.assertIsNone(execute(receiver, {**request, "catalog": {}})[1]["value"]["correct_target"])
        request.update(q="Q10", catalog={"complete": True, "parts": {"unseen": {}}})
        self.assertEqual(execute(receiver, request)[1]["status"], "hold")
        observations[-1].update(action="detach", target_id="other")
        receiver = Receiver(encode(deliver(produce(observations, {}), "W", 4)))
        self.assertEqual(execute(receiver, dict(q="Q8", coverage="latest", part="A"))[1]["status"], "hold")

    def test_relation_retraction_ambiguity_and_source_gap(self):
        observations, _ = fixture()
        request = dict(q="Q11", coverage="latest", utterance="speech")
        for update in (
            dict(kind="relation", action="retract", relation_id="part"),
            dict(kind="relation", action="add", relation_id="part2", relation_kind="refers_to_part",
                 subject_id="speech", target_id="B"),
            dict(kind="gap"),
        ):
            current = observations[:-1] + [{**observations[-1], **update}]
            receiver = Receiver(encode(deliver(produce(current, {}), "W", 4)))
            self.assertEqual(execute(receiver, request)[1]["status"], "hold")


if __name__ == "__main__":
    unittest.main()
