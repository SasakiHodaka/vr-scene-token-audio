import unittest

from pathlib import Path
from tempfile import TemporaryDirectory
from test_unity_observation_pipeline import records
from scene_token_contract_composition import (compose, digest, judgment_value, normalize,
                                              representations, resolve_references)
from unity_observation_pipeline import Receiver, deliver, encode, produce
from scene_token_live_preview import CompositionSource


def sample(*, direct=True, alternative_part=False, phase_part=True, phase_target="A"):
    def rel(rid, kind, subject, target):
        return dict(kind="relation", action="add", relation_id=rid, relation_kind=kind,
                    subject_id=subject, target_id=target)
    return records([
        (0, dict(kind="session_start")),
        (0, dict(kind="operation", object_id="A", action="attach", target_id="socket")),
        (0, rel("u-phase", "refers_to", "U", "phase")),
        *([(0, rel("phase-part", "uses_part", "phase", phase_target))] if phase_part else []),
        *([(0, rel("direct", "refers_to_part", "U", "A"))] if direct else []),
        *([(0, rel("other-part", "uses_part", "phase", "B"))] if alternative_part else []),
        (1, dict(kind="operation", object_id="A", action="grab", target_id="")),
        (2, dict(kind="pose", object_id="A", actor_id="", has_position=True,
                 position={"x": 1.1, "y": 2.2, "z": 3.3})),
        (3, dict(kind="session_end")),
    ])


def request(purpose, subject, precision, proof="state", **kwargs):
    return dict(purpose=purpose, subject=subject, precision=precision, proof=proof, **kwargs)


class SceneTokenContractCompositionTests(unittest.TestCase):
    def setUp(self):
        self.packet = produce(sample(), {})

    def receive(self, contract="F"):
        return Receiver(encode(deliver(self.packet, contract, 3)))

    def test_explicit_selection_overrides_task_and_stage_defaults(self):
        rc = self.receive()
        req = request("position", "A", "side")
        baseline = compose(rc, [req])["judgments"]
        for context in ({"task": "repair"}, {"role": "learner"}, {"skill": "novice"}, {"stage": "after"}):
            self.assertEqual(compose(rc, [{**req, **context}])["judgments"], baseline)

    def test_task_and_stage_defaults_select_history_precision_and_proof(self):
        rc = self.receive()
        def selected(**context):
            result = compose(rc, [{"purpose":"operations","subject":"A",**context}])
            fragment = result["fragments"][result["judgments"][0]]
            return fragment, result["decisions"][0]

        assembly_during, _ = selected(task="assembly", stage="during", role="learner")
        repair, repair_decision = selected(task="repair", stage="during", role="learner")
        prepare, prepare_decision = selected(task="assembly", stage="before", role="learner")
        audit, audit_decision = selected(task="assembly", stage="after", role="learner")
        self.assertEqual((assembly_during["precision"], assembly_during["proof"]),
                         ("target-order", "state"))
        self.assertEqual((repair["precision"], repair["proof"]), ("timed", "root"))
        self.assertEqual(repair_decision["selection_basis"],
                         {"precision":"task_default","proof":"task_default"})
        self.assertEqual((prepare["precision"], prepare["proof"]), ("target-order", "state"))
        self.assertEqual(prepare_decision["selection_basis"]["precision"], "stage_default")
        self.assertEqual((audit["precision"], audit["proof"]), ("timed", "root"))
        self.assertEqual(audit_decision["selection_basis"]["proof"], "stage_default")

        explicit = selected(task="repair", stage="after", role="learner",
                            precision="ordered", proof="state")
        self.assertEqual((explicit[0]["precision"], explicit[0]["proof"]), ("ordered", "state"))
        self.assertEqual(explicit[1]["selection_basis"],
                         {"precision":"explicit","proof":"explicit"})

    def test_recipient_defaults_select_shared_token_precision_and_evidence(self):
        rc = self.receive()
        outputs = {}
        for role in ("learner", "expert", "ai", "observer"):
            result = compose(rc, [{"purpose":"position", "subject":"A", "role":role}])
            fragment = result["fragments"][result["judgments"][0]]
            outputs[role] = (fragment, result["decisions"][0])
        learner, learner_decision = outputs["learner"]
        expert, expert_decision = outputs["expert"]
        ai, ai_decision = outputs["ai"]
        observer, observer_decision = outputs["observer"]
        self.assertEqual((learner["precision"], learner["proof"]), ("xyz", "state"))
        self.assertEqual((expert["precision"], expert["proof"]), ("xyz", "root"))
        self.assertEqual((ai["precision"], ai["proof"]), ("xyz", "root"))
        self.assertEqual((observer["precision"], observer["proof"]), ("side", "reference"))
        self.assertEqual(learner["purpose"], expert["purpose"])
        self.assertEqual(learner["subject"], expert["subject"])
        self.assertEqual(learner_decision["selection_basis"]["proof"], "recipient_default")
        self.assertEqual(expert_decision["selection_basis"]["proof"], "recipient_default")
        self.assertEqual(ai_decision["context"]["role"], "ai")
        self.assertEqual(observer_decision["selection_basis"]["precision"], "recipient_default")
        experienced = compose(rc, [{"purpose":"position","subject":"A","role":"learner",
                                    "skill":"experienced"}])
        experienced_fragment = experienced["fragments"][experienced["judgments"][0]]
        self.assertEqual(experienced_fragment["proof"], "root")
        self.assertEqual(compose(rc, [{"purpose":"position","subject":"A",
                           "role":"learner","max_age":0}])["judgments"], [None])

    def test_precision_relationships_range_and_batch_deduplication(self):
        rc = self.receive()
        root = request("position", "A", "xyz")
        reqs = [root, root, request("position", "A", "side"), request("speech-target", "U", "part"),
                request("operations", "A", "counts")]
        composed = compose(rc, reqs)
        self.assertEqual(composed["judgments"][0], composed["judgments"][1])
        self.assertEqual(composed["decisions"][0]["rejected"]["horizontal-side"], "insufficient-spatial-precision")
        self.assertEqual(composed["decisions"][2]["selected"], "horizontal-side")
        choices, _ = representations(rc, normalize(reqs[3]))
        self.assertEqual(set(choices), {"direct-relation", "relation-path"})
        for name, expected in (("timed", {"time", "id", "sequence", "action"}),
                               ("ordered", {"id", "sequence", "action"})):
            c = compose(rc,[request("operations", "A", name)])
            f = c["fragments"][c["judgments"][0]]
            self.assertEqual(set(f["value"]["operations"][0]), expected)
        value = judgment_value(composed["fragments"][composed["judgments"][4]])
        self.assertEqual(value["counts"], {"attach": 1, "grab": 1})
        self.assertIsNone(compose(self.receive("W"), [reqs[4]])["judgments"][0])
        self.assertIsNotNone(compose(self.receive("W"), [{**reqs[4], "from": 3}])["judgments"][0])
        self.assertIsNone(compose(rc, [{**root, "max_age": 0}])["judgments"][0])

    def test_target_order_spine_is_a_lossless_compact_operation_representation(self):
        rc = self.receive()
        req = request("operations", "A", "target-order", "root")
        choices, rejected = representations(rc, normalize(req))
        self.assertEqual(set(choices), {"target-sequence"})
        self.assertEqual(rejected["observed-history"], "action-and-time-fields-not-requested")
        result = compose(rc, [req])
        fragment = result["fragments"][result["judgments"][0]]
        self.assertEqual(fragment["format"], "target-sequence")
        self.assertEqual(judgment_value(fragment)["targets"], ["socket", None])
        expected_ids = sorted(event["event_id"] for frame in rc.tokens for event in frame["events"]
                              if event["kind"] == "operation" and event["object_id"] == "A")
        self.assertEqual(fragment["evidence"]["ids"], expected_ids)

    def test_target_order_holds_when_every_target_identifier_is_missing(self):
        events=sample()
        for event in events:
            if event.get("kind")=="operation":
                event["target_id"]=""
        packet=produce(events,{})
        receiver=Receiver(encode(deliver(packet,"F",3)))
        choices,rejected=representations(receiver,normalize(
            request("operations","A","target-order","state")))
        self.assertNotIn("target-sequence",choices)
        self.assertEqual(rejected["target-sequence"],"all-target-identifiers-unavailable")
        composed=compose(receiver,[request("operations","A","target-order","state")])
        self.assertEqual(composed["judgments"],[None])
        self.assertEqual(composed["decisions"][0]["reason"],"insufficient-information")

    def test_delayed_record_verification_rejects_wrong_hash_or_version(self):
        rc = self.receive()
        out = compose(rc, [request("position", "A", "xyz", "reference")])
        f = out["fragments"][out["judgments"][0]]
        self.assertEqual(f["evidence"]["references"]["unit/6"], digest(rc.evidence["unit/6"]))
        self.assertEqual(resolve_references(f, out["version"], {})["status"], "hold")
        self.assertEqual(resolve_references(f, {**out["version"], "at": 4}, rc.evidence)["status"], "hold")
        self.assertEqual(resolve_references(f, out["version"], rc.evidence)["status"], "known")

    def test_ambiguous_or_missing_path_cannot_replace_the_direct_target(self):
        req = request("speech-target", "U", "part", "root")
        for explicit, ambiguous, phase_part, selected, reason in (
            (False, False, True, "relation-path", None),
            (True, True, True, "direct-relation", "multiple-targets"),
            (False, True, True, None, "multiple-targets"),
            (False, False, False, None, "relation-path-incomplete"),
        ):
            with self.subTest(explicit=explicit, ambiguous=ambiguous, phase_part=phase_part):
                packet = produce(sample(direct=explicit, alternative_part=ambiguous, phase_part=phase_part), {})
                decision = compose(Receiver(encode(deliver(packet, "F", 3))), [req])["decisions"][0]
                self.assertEqual(decision["selected"], selected)
                self.assertEqual(decision["rejected"].get("relation-path"), reason)

    def test_conflicting_unique_path_does_not_replace_explicit_target(self):
        packet = produce(sample(phase_target="B"), {})
        receiver = Receiver(encode(deliver(packet, "F", 3)))
        result = compose(receiver, [request("speech-target", "U", "part", "root")])
        decision = result["decisions"][0]
        self.assertEqual(decision["selected"], "direct-relation")
        self.assertEqual(decision["rejected"]["relation-path"], "different-from-explicit-target")
        self.assertEqual(judgment_value(result["fragments"][result["judgments"][0]]), "A")

    def test_source_waits_for_closed_window_and_flags_partial_write(self):
        observations = sample()
        with TemporaryDirectory() as directory:
            file = Path(directory) / "observations.jsonl"
            prefix = b"".join(encode(row) + b"\n" for row in observations[:6])
            file.write_bytes(prefix)
            source = CompositionSource(file, {})
            self.assertEqual(source.view("full").at, 0)
            file.write_bytes(prefix + b'{"incomplete":')
            self.assertEqual(source.view("full").at, 0)
            self.assertTrue(source.pending)
            file.write_bytes(b"".join(encode(row) + b"\n" for row in observations))
            self.assertEqual(source.view("latest").at, 3)
            self.assertFalse(source.pending)


if __name__ == "__main__":
    unittest.main()
