import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from make_offline_scene_fixture import fixture
from make_scene_validation_fixtures import scenarios
from offline_scene_token import SCHEMA, encode, evaluate, load_json, validate
from scene_token_validation import (FORMATS, benchmark, load_truth, produce, receive,
                                    run_suite, schedule, score, work_answer)

ROOT = Path(__file__).resolve().parents[2]
SUITE = ROOT / "docs/fixtures/avsp-validation-v1"


class SceneTokenValidationTests(unittest.TestCase):
    def test_v1_results_preserved_but_denominators_separated(self):
        queries = load_json((ROOT / "docs/fixtures/offline-avsp-queries-v1.json").read_bytes())
        report, _ = evaluate(fixture(), queries, 1, 0)
        rows = report["conditions"]
        self.assertEqual([6, 11, 16], [rows[c]["required_correct"] for c in ("C1", "C2", "C3")])
        self.assertEqual([6, 11, 16], [rows[c]["within_condition_state_accuracy"]["total"] for c in ("C1", "C2", "C3")])
        self.assertTrue(all(r["within_condition_state_accuracy"]["accuracy"] == 1 for r in rows.values()))
        self.assertTrue(all(r["shared_audio_spatial_state_accuracy"] == {"correct": 6, "total": 6, "accuracy": 1} for r in rows.values()))

    def test_authored_observations_regenerate_without_access_to_truth(self):
        for name, doc in scenarios().items():
            self.assertEqual(doc, load_json((SUITE / (name+"-observations.json")).read_bytes()))

    def test_equal_information_all_representations_and_same_time_events(self):
        for name, doc in scenarios().items():
            doc = copy.deepcopy(doc)
            # Simultaneous observed times must not erase intermediate transitions.
            doc["events"][1]["occurred_at_s"] = 1
            doc["events"][1]["observed_at_s"] = doc["events"][0]["observed_at_s"]
            for condition in ("C1", "C2", "C3"):
                token = produce(doc, condition, "scene_token", schedule(doc, .5))
                for representation in FORMATS:
                    with self.subTest(case=name, condition=condition, representation=representation):
                        payload = produce(doc, condition, representation, schedule(doc, .5))
                        self.assertEqual(token["observations"], receive(encode(payload), representation))
                self.assertEqual(token, produce(doc, condition, "event_log", schedule(doc, .5)))

    def test_expected_answers_cannot_change_wire(self):
        doc = scenarios()["failed-retry"]
        truth = load_truth(SUITE / "failed-retry-truth.json", doc)
        before, wires = benchmark(doc, truth, repeats=1)
        changed = copy.deepcopy(truth)
        changed["tasks"][0]["expected"] = False
        after, other_wires = benchmark(doc, changed, repeats=1)
        self.assertEqual(wires, other_wires)
        self.assertEqual(before["variants"]["C3/scene_token"]["correct"]-1,
                         after["variants"]["C3/scene_token"]["correct"])

    def test_unobserved_failure_is_abstention_even_in_c3(self):
        doc = scenarios()["unobserved-failure"]
        truth = load_truth(SUITE / "unobserved-failure-truth.json", doc)
        result, _ = benchmark(doc, truth, repeats=1)
        for representation in FORMATS:
            row = result["variants"]["C3/"+representation]
            self.assertEqual((4, 6, 4), (row["correct"], row["total"], row["answered"]))
            self.assertIsNone(next(q for q in row["answers"] if q["query_id"] == "physical-failure-unobserved")["actual"])

    def test_history_tasks_rework_wrong_part_and_resume(self):
        cases = scenarios()
        for name in ("wrong-part", "rework", "interrupt-resume", "failed-retry"):
            doc = cases[name]
            truth = load_truth(SUITE / (name+"-truth.json"), doc)
            for q in truth["tasks"]:
                ref = {k: q[k] for k in ("at_sequence", "kind", "args")}
                with self.subTest(case=name, query=q["query_id"]):
                    self.assertEqual(q["expected"], work_answer(doc, ref))

    def test_no_future_and_false_is_a_valid_answer(self):
        doc = scenarios()["rework"]
        ref = dict(at_sequence=6, kind="completion_confirmed", args={"process_id": "assembly"})
        self.assertIs(work_answer(doc, ref), False)
        self.assertEqual({"correct": 1, "total": 2, "accuracy": .5, "answered": 1,
                          "coverage": .5, "selective_accuracy": 1, "unknown_expected": 0,
                          "unsupported_claims": 0}, score([False, None], [False, True]))

    def test_schema_extension_is_explicit(self):
        for name in ("failed-retry", "interrupt-resume"):
            doc = copy.deepcopy(scenarios()[name])
            doc["schema"] = SCHEMA
            with self.assertRaises(ValueError): validate(doc)
        self.assertEqual(SCHEMA, validate(fixture())["schema"])

    def test_null_update_is_preserved_in_full_snapshots(self):
        doc = fixture()
        wire = encode(produce(doc, "C3", "full_state", schedule(doc, 1)))
        restored = receive(wire, "full_state")
        self.assertIsNone(restored["events"][-1]["facts"]["occlusion"])
        self.assertEqual(doc, restored)

    def test_truth_identity_and_review_claim_need_evidence(self):
        doc = scenarios()["failed-retry"]
        truth = load_truth(SUITE / "failed-retry-truth.json", doc)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            for mutate in ("session", "provenance", "review", "argument"):
                changed = copy.deepcopy(truth)
                if mutate == "session": changed["session_id"] = "another-session"
                if mutate == "provenance": changed["provenance"] = "measured"
                if mutate == "review": changed["annotation_status"] = "independently_reviewed"
                if mutate == "argument": changed["tasks"][0]["args"]["expected"] = True
                path.write_bytes(encode(changed))
                with self.subTest(mutation=mutate), self.assertRaises(ValueError): load_truth(path, doc)

    def test_snapshot_frequency_changes_cost_not_answers(self):
        doc = scenarios()["rework"]
        self.assertEqual(doc["events"][-1]["observed_at_s"], max(schedule(doc, 2)))
        coarse = produce(doc, "C3", "full_state", schedule(doc, 2))
        fine = produce(doc, "C3", "full_state", schedule(doc, .25))
        self.assertGreater(len(encode(fine)), len(encode(coarse)))
        self.assertEqual(receive(encode(coarse), "full_state"), receive(encode(fine), "full_state"))

    def test_snapshot_corruption_rejected(self):
        doc = scenarios()["rework"]
        payload = produce(doc, "C3", "full_state", schedule(doc, 1))
        payload["snapshots"][-1]["entities"][0]["last_event"]["event_id"] = "e1"
        with self.assertRaises(ValueError): receive(encode(payload), "full_state")

    def test_suite_end_to_end_and_refuses_output_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "run"
            report = run_suite(SUITE / "suite.json", output, repeats=1)
            self.assertEqual(5, len(report["cases"]))
            self.assertFalse(report["independent_human_validation_completed"])
            self.assertEqual([10, 25, 39], [report["summary"][c+"/scene_token"]["correct"] for c in ("C1", "C2", "C3")])
            self.assertTrue(all(c["event_log_wire_identical"] and c["representations_agree"] for c in report["cases"]))
            self.assertTrue((output / "0/C3-full_state-restored.json").is_file())
            with self.assertRaises(FileExistsError): run_suite(SUITE / "suite.json", output, repeats=1)

    def test_empty_score_and_invalid_benchmark_controls(self):
        self.assertIsNone(score([], [])["accuracy"])
        for interval in (0, -1, float("nan"), True, .000001):
            with self.subTest(interval=interval), self.assertRaises(ValueError): schedule(fixture(), interval)
        with self.assertRaises(ValueError): produce(fixture(), "C1", "unknown", [])


if __name__ == "__main__":
    unittest.main()
