import copy
import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_information_ablation import PROFILES, PartialReceiver, generate_case, project, run
from offline_scene_token import encode, load_json

FIXTURES = Path(__file__).resolve().parents[2] / "docs/fixtures/information-ablation-v1"


class InformationAblationTests(unittest.TestCase):
    def setUp(self):
        self.suite = load_json((FIXTURES / "suite.json").read_bytes())
        self.cases = {c["id"]: c for c in self.suite["cases"]}

    def packet(self, name):
        return generate_case(self.cases[name], FIXTURES)

    def query(self, name, qid):
        truth = load_json((FIXTURES/self.cases[name]["queries"]).read_bytes())
        return next(row["query"] for row in truth["questions"] if row["id"] == qid)

    def test_full_and_no_state_answer_every_frozen_question_identically(self):
        for name, case in self.cases.items():
            p = self.packet(name)
            for row in load_json((FIXTURES/case["queries"]).read_bytes())["questions"]:
                for mode in ("full", "no_state"):
                    actual = PartialReceiver(encode(project(p, mode))).query(row["query"])
                    self.assertEqual(row["expected"], {k: actual[k] for k in ("status", "value")}, (name, mode, row["id"]))

    def test_projection_does_not_mutate_original_or_use_truth(self):
        p = self.packet("audio-motors"); before = encode(p)
        for mode in PROFILES: project(p, mode)
        self.assertEqual(before, encode(p))
        # Generator accepts only observations/catalog/application declarations.
        self.assertNotIn("expected", before.decode())
        self.assertNotIn("query", before.decode())

    def test_event_removal_uses_redundant_caches_when_recoverable(self):
        reader = PartialReceiver(encode(project(self.packet("failed-retry"), "no_events")))
        self.assertEqual(1, reader.query(self.query("failed-retry", "grabs"))["value"])
        self.assertEqual(["started", "completed"], reader.query(self.query("failed-retry", "process-history"))["value"])

    def test_indistinguishable_projections_with_different_required_answers(self):
        for pair in self.suite["counterexample_pairs"]:
            with self.subTest(profile=pair["profile"]):
                left, right = (self.packet(pair[k]) for k in ("left", "right"))
                q = self.query(pair["left"], pair["different_question"])
                self.assertNotEqual(PartialReceiver(encode(left)).query(q)["value"], PartialReceiver(encode(right)).query(q)["value"])
                self.assertEqual(encode(project(left, pair["profile"])), encode(project(right, pair["profile"])))

    def test_relation_loss_does_not_erase_speech_state(self):
        reader = PartialReceiver(encode(project(self.packet("audio-motors"), "no_relations")))
        self.assertTrue(reader.query(self.query("audio-motors", "speaking"))["value"])
        self.assertEqual("unknown", reader.query(self.query("audio-motors", "target"))["status"])

    def test_clock_loss_preserves_ordinal_history_but_not_physical_time(self):
        reader = PartialReceiver(encode(project(self.packet("dense-two"), "no_time")))
        self.assertEqual(["grab", "release", "grab"], reader.query(self.query("dense-two", "history"))["value"])
        self.assertEqual("unknown", reader.query(self.query("dense-two", "physical-order"))["status"])

    def test_provenance_loss_does_not_erase_values_and_cannot_establish_truth(self):
        reader = PartialReceiver(encode(project(self.packet("dense-two"), "no_evidence")))
        self.assertEqual("grab", reader.query(self.query("dense-two", "last-operation"))["value"])
        self.assertEqual("unknown", reader.query(self.query("dense-two", "source"))["status"])

    def test_explicit_unknown_does_not_become_false_or_zero(self):
        reader = PartialReceiver(encode(self.packet("unobserved-failure")))
        self.assertEqual("unknown", reader.query(self.query("unobserved-failure", "operation"))["status"])
        self.assertEqual(0, reader.query(self.query("unobserved-failure", "grabs"))["value"])

    def test_evidence_removed_from_encoded_state_keys_and_event_endpoints(self):
        p = self.packet("dense-two")
        p["context"]["tokens"][-1]["state_end"]['["process","assembly","evidence_id"]'] = {"value": "secret-source"}
        stripped = encode(project(p, "no_evidence")).decode()
        self.assertNotIn("secret-source", stripped)
        self.assertNotIn('"event","e2"', stripped)

    def test_report_writes_per_question_results_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"results"
            report = run(FIXTURES/"suite.json", out, repeats=1)
            self.assertEqual(87, report["variants"]["full"]["correct"])
            self.assertTrue(all(v["false_assertions"] == 0 for v in report["variants"].values()))
            self.assertTrue(all(p["projected_bytes_identical"] for p in report["counterexamples"]))
            self.assertEqual(12, len(report["variants"]["no_events"]["lost_answer_ids"]))
            with self.assertRaises(ValueError): run(FIXTURES/"suite.json", out, repeats=1)


if __name__ == "__main__": unittest.main()
