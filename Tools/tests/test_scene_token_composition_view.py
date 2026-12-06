import unittest

from test_compound_judgment import fixture
from scene_token_composition_view import compare
from scene_token_pc_preview import render_comparison
from unity_observation_pipeline import produce


class CompositionViewTests(unittest.TestCase):
    def setUp(self):
        observations, _ = fixture()
        self.packet = produce(observations, {})
        self.design = {"session_id": self.packet["metadata"]["session_id"], "cases": [
            {"id": question, "at": 4, "request": {"question": question, "task": "phase",
                                                "part": "A", "utterance": "speech"}}
            for question in ("progress", "operations", "reattach", "speech-target", "speech-context", "join")
        ]}

    def test_speech_relation_alternatives_use_the_same_delivery_and_observed_target(self):
        observations, _ = fixture()
        row = next(row for row in observations if row.get("action") == "release")
        row.update(kind="relation", action="add", relation_id="step-part", relation_kind="uses_part",
                   subject_id="phase", target_id="A", known=True)
        alternatives = compare(produce(observations, {}), self.design)["speech_relation_alternatives"]
        latest = next(row for row in alternatives if row["condition"] == "W")
        self.assertTrue(latest["equivalent"])
        self.assertEqual(set(latest["candidates"]), {"direct-relation", "relation-path"})
        self.assertEqual(len(latest["candidates"]["relation-path"]["evidence"]["ids"]), 2)
        row["target_id"] = "B"
        alternatives = compare(produce(observations, {}), self.design)["speech_relation_alternatives"]
        latest = next(row for row in alternatives if row["condition"] == "W")
        self.assertFalse(latest["equivalent"])
        self.assertEqual(latest["rejected"]["relation-path"], "different-from-explicit-target")

    def test_content_and_coverage_change_only_supported_judgments(self):
        rows = {(row["case"], row["condition"], row["composition"]): row
                for row in compare(self.packet, self.design)["rows"]}
        self.assertEqual(rows["progress", "W", "C3"]["answer"]["value"], "completed")
        self.assertEqual(rows["progress", "W", "C2"]["answer"]["status"], "hold")
        self.assertEqual(rows["speech-target", "W", "C5"]["answer"]["value"], "A")
        self.assertEqual(rows["speech-target", "W", "without-relations"]["answer"]["status"], "hold")
        context = rows["speech-context", "F", "C6"]["answer"]
        self.assertEqual(context["value"]["process_at_speech"], "started")
        self.assertIn("unit/5", context["records"])
        self.assertEqual(rows["speech-context", "F", "without-work"]["answer"]["status"], "hold")
        self.assertEqual(rows["reattach", "F", "C2"]["answer"]["value"]["observed_reattachments"][0]["detach_id"],
                         "unit/3")
        for question in ("operations", "reattach", "speech-context", "join"):
            self.assertEqual(rows[question, "R", "C5"]["answer"]["status"], "hold")
        self.assertEqual(rows["join", "F", "C6"]["answer"]["value"]["observed_attach_count"], 2)
        self.assertLess(rows["progress", "F", "C6"]["bytes"], rows["progress", "F", "C5"]["bytes"])

    def test_session_binding_and_safe_embedded_report(self):
        self.design["cases"][0]["context"] = {"note": "</script><script>alert(1)</script>"}
        report = compare(self.packet, self.design)
        page = render_comparison({**report, "declared_evidence_kind": "synthetic"})
        self.assertNotIn("</script><script>alert(1)", page)
        self.assertIn(r"\u003c/script>", page)
        self.design["session_id"] = "different-session"
        with self.assertRaisesRegex(ValueError, "does not match capture"):
            compare(self.packet, self.design)

    def test_metrics_measure_annotated_roots_at_the_receiver(self):
        case = self.design["cases"][0]
        self.design["cases"] = [case]
        self.design["provenance"] = "test fixture"
        baseline = compare(self.packet, self.design)
        answer = next(row["answer"] for row in baseline["rows"]
                      if row["condition"] == "F" and row["composition"] == "C3")
        case["context"] = {"role": "expert", "skill": "preset-1", "stage": "after-attach"}
        case["expected"] = {"F": {"value": answer["value"], "roots": answer["evidence_ids"]}, "R": {}}
        report = compare(self.packet, self.design)
        summary = {(row["condition"], row["composition"]): row for row in report["summary"]}
        self.assertEqual(summary["F", "C3"]["required_root_retention"], 1)
        self.assertEqual(summary["F", "C2"]["required_root_retention"], 0)
        self.assertEqual(summary["F", "C3"]["scores"], {"correct": 1})
        self.assertEqual(summary["F", "C2"]["scores"], {"unexpected-hold": 1})
        self.assertIsNone(summary["W", "C3"]["required_root_retention"])
        self.assertEqual(summary["R", "C3"]["false_assertions"], 1)
        self.assertGreater(summary["F", "C3"]["processing_ns"], 0)
        self.assertEqual({(group["dimension"], group["value"]) for group in report["context_summary"]},
                         {("role", "expert"), ("skill", "preset-1"), ("stage", "after-attach")})

    def test_grasp_does_not_replace_a_speech_target(self):
        observations, _ = fixture()
        latest_grab = next(row for row in observations if row.get("action") == "grab")
        latest_grab["object_id"] = "B"
        self.design["cases"] = [case for case in self.design["cases"] if case["id"] == "speech-target"]

        def answer():
            rows = compare(produce(observations, {}), self.design)["rows"]
            return next(row["answer"] for row in rows
                        if row["condition"] == "F" and row["composition"] == "C5")

        self.assertEqual(answer()["value"], "A")
        target = next(row for row in observations if row.get("relation_kind") == "refers_to_part")
        target.update(known=False, target_id=None)
        self.assertEqual(answer()["status"], "hold")
