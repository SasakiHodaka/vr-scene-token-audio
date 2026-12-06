from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from test_scene_token_work_support import KNOWLEDGE, fixture
from run_scene_token_session import capture_summary, commands, completed, integration_preflight
from scene_token_work_support import attach_training_labels
from summarize_scene_token_session import aggregate, assess_skill, learner_history, summarize
from unity_observation_pipeline import encode, load_json


class SessionToolsTests(unittest.TestCase):
    def test_preflight_reports_missing_configuration_without_exposing_credentials(self):
        model_key = "private-test-model-key"
        args = SimpleNamespace(log=None, listen="127.0.0.1", cert=None, key=None, port=8765,
                               knowledge=None, model="test", model_url="http://127.0.0.1:8000/chat/completions",
                               windows_asr=None)
        report = integration_preflight(args, {"SCENE_TOKEN_MODEL_API_KEY": model_key})
        self.assertFalse(report["configuration_ready"])
        self.assertTrue(report["checks"]["model_endpoint_configuration"])
        self.assertTrue(report["checks"]["model_bearer_configured"])
        self.assertFalse(report["checks"]["matching_active_capture_and_work_knowledge"])
        self.assertNotIn(model_key, repr(report))

    def test_baseline_process_plan_cannot_start_proposed_coaching(self):
        args = SimpleNamespace(log=Path("observations.jsonl"), listen="127.0.0.1", cert=None, key=None,
                               port=8765, knowledge=None, model=None, model_url=None, windows_asr=None,
                               learned_policy=None)
        records = [{**r, "support_condition": "baseline"} for r in fixture()[:-1]]
        jobs = commands(args, records, {"SCENE_TOKEN_PREVIEW_SECRET": "test-capture-secret"}, "worker")
        self.assertEqual(set(jobs), {"preview"})
        self.assertIn("--baseline", jobs["preview"])
        self.assertNotIn("--coach", jobs["preview"])
        args.learned_policy = Path("policy.json")
        with self.assertRaisesRegex(ValueError, "camera condition"):
            commands(args, records, {"SCENE_TOKEN_PREVIEW_SECRET": "test-capture-secret"}, "worker")
        args.learned_policy = None
        args.listen = "192.0.2.1"
        with self.assertRaisesRegex(ValueError, "certificate"):
            commands(args, records, {}, "worker")

    def test_completed_requires_an_entire_last_record(self):
        with TemporaryDirectory() as folder:
            log = Path(folder) / "observations.jsonl"
            log.write_bytes(encode(fixture()[-1]))
            self.assertFalse(completed(log))
            with log.open("ab") as stream:
                stream.write(b"\n")
            self.assertTrue(completed(log))

    def test_closing_summary_collects_scoped_evidence_in_no_support_condition(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            log, knowledge, output = (folder / name for name in ("observations.jsonl", "knowledge.json", "summary.json"))
            log.write_bytes(b"".join(encode({**row, "support_condition": "none"}) + b"\n" for row in fixture()))
            knowledge.write_bytes(encode(KNOWLEDGE))
            capture_summary(log, output, knowledge)
            summary = load_json(output.read_bytes())
            self.assertEqual(summary["condition"], "none")
            self.assertEqual(summary["work"]["correct_target_attachment_ids"], ["unit/8"])
            self.assertEqual({source["file"] for source in summary["sources"]}, {log.name, knowledge.name})

    def test_summary_keeps_scope_and_provenance(self):
        records = [{**r, "support_condition": "proposed"} for r in fixture()]
        result = summarize(records, [], [], KNOWLEDGE)
        self.assertEqual(result["work"]["correct_target_attachment_ids"], ["unit/8"])
        self.assertAlmostEqual(result["work"]["observed_duration_s"], 2.1)
        self.assertEqual(aggregate([result])["groups"][0]["execution_mode"], "unity_pc_automation")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            aggregate([result, result])
        with self.assertRaisesRegex(ValueError, "another session"):
            summarize(records, [], [{"session_id": "other", "clock_id": "wrong"}])

    def test_integration_link_requires_the_approved_display_and_later_scoped_outcomes(self):
        records = [{**row, "support_condition": "proposed"} for row in fixture()]
        identity = {**{field: records[0][field] for field in ("session_id", "clock_id")}, "support_id": "approval"}
        token = {"delivery": {"at_s": 3}, "tokens": [{"snapshot": {"last_sequence": 10}}]}
        decision = {**identity, "event": "decision", "decision": {"evidence_ids": [], "status": "guide"},
                    "expert_command": {"text": "Mount the board", "kind": "direct"}, "token": token}
        followup = {**identity, "event": "after", "token": token, "operations_and_phases": records[8:10]}
        presentation = {**identity, "event_type": "presented", "unity_displayed_at_s": 1.1,
                        "token_at_s": 1, "token_sequence": 8, "dialogue_action": "direct",
                        "displayed_text": "Board\nMount the board"}
        def linked(events, shown):
            return summarize(records, events, [shown], KNOWLEDGE)["linked_approval_display_attachment_and_completion"]
        self.assertEqual(linked([decision, followup], presentation), ["approval"])
        self.assertEqual(linked([decision, followup], {**presentation, "displayed_text": "Previously approved"}), [])
        self.assertEqual(linked([decision, {**followup, "operations_and_phases": records[8:9]}], presentation), [])

    def test_history_separates_learners_conditions_and_incomplete_captures(self):
        records = [{**r, "support_condition": "proposed"} for r in fixture()]
        baseline = summarize(records, [], [], KNOWLEDGE)
        gap = {**baseline, "session_id": "gap", "gap_ids": ["gap/1"]}
        other = {**baseline, "session_id": "other", "condition": "none"}
        history = learner_history([baseline, gap, other], {
            baseline["session_id"]: "L01", "gap": "L01", "other": "L02",
        })
        first, second = history["groups"]
        self.assertEqual(first["scoped_gap_free"], 1)
        self.assertEqual(first["eligible_started"], 1)
        self.assertEqual(first["observed_completion_rate"], 1)
        self.assertEqual(len(first["sessions"]), 2)
        self.assertEqual((second["learner"], second["condition"]), ("L02", "none"))
        with self.assertRaisesRegex(ValueError, "must match"):
            learner_history([baseline], {"unknown-session": "L01"})
        criteria = {"minimum_started": 2, "completion_rate_threshold": .9, "maximum_other_target_attachments": 0,
                    "overrides": [{"learner": "L01", "task": first["task"], "execution_mode": first["execution_mode"],
                                   "condition": "proposed", "level": "experienced", "reason": "Expert review"}]}
        assess_skill(history, criteria)
        self.assertEqual(first["skill_assessment"]["estimated_level"], "unknown")
        self.assertEqual(first["skill_assessment"]["effective_level"], "experienced")
        self.assertEqual(second["skill_assessment"]["effective_level"], "unknown")

    def test_training_labels_remain_separate_from_observed_outcomes(self):
        identity = {"session_id": "capture", "clock_id": "clock", "support_id": "hint"}
        example = {**identity, "observations_after_presentation": [{"kind": "operation", "action": "attach"}]}
        annotation = {**identity, "provenance": "fixture review", "labels": {"support_effect": "unknown"}}
        self.assertIsNone(attach_training_labels([example], [])[0]["training_annotation"])
        labeled = attach_training_labels([example], [annotation])[0]
        self.assertEqual(labeled["observations_after_presentation"], example["observations_after_presentation"])
        self.assertEqual(labeled["training_annotation"]["labels"], {"support_effect": "unknown"})
        with self.assertRaisesRegex(ValueError, "unique exported"):
            attach_training_labels([example], [{**annotation, "clock_id": "other"}])
        with self.assertRaisesRegex(ValueError, "unique exported"):
            attach_training_labels([example], [annotation, annotation])
