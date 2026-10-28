import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validate_scenarios import validate

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "docs/fixtures/scenario-design-v0.1.json"
SCRIPT = ROOT / "Tools/validate_scenarios.py"


class ScenarioValidatorTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def approved(self):
        # Synthetic approval only in this in-memory test, never in the real fixture.
        self.data["scenarios"] = [self.data["scenarios"][0]]
        case = self.data["scenarios"][0]
        case["events"][-1]["at_s"] = 2
        case["deadline"]["at_s"] = 2
        case["review"] = dict(status="reviewed", reviewer="synthetic-test-reviewer",
                              date="2026-10-28", rationale="Synthetic test approval.")
        return case

    def codes(self, data=None):
        return {i["code"] for i in validate(self.data if data is None else data)["issues"]}

    def test_twelve_drafts_are_valid_but_not_evaluation_data(self):
        before = copy.deepcopy(self.data)
        result = validate(self.data)
        self.assertEqual([s["id"] for s in self.data["scenarios"]], [f"S{i:02d}" for i in range(1, 13)])
        self.assertEqual(result["status"], "WARNING")
        self.assertEqual(result["eligible_count"], 0)
        self.assertEqual(sum(i["code"] == "STRUCTURE_VALID" for i in result["issues"]), 12)
        self.assertEqual(self.data, before)

    def test_reviewed_valid_case_is_exported_without_aliasing_input(self):
        self.approved()
        result = validate(self.data)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["eligible_count"], 1)
        result["evaluation_data"]["scenarios"][0]["label"]["recipients"].clear()
        self.assertEqual(self.data["scenarios"][0]["label"]["recipients"], ["B"])

    def test_incomplete_approval_or_deadline_blocks_export(self):
        for change in ("reviewer", "date", "deadline"):
            with self.subTest(change=change):
                self.setUp()
                case = self.approved()
                if change == "deadline":
                    case["deadline"]["at_s"] = None
                else:
                    case["review"][change] = None
                self.assertEqual(validate(self.data)["eligible_count"], 0)

    def test_rejected_case_is_not_exported(self):
        case = self.approved()
        case["review"]["status"] = "rejected"
        self.assertEqual(validate(self.data)["eligible_count"], 0)

    def test_invalid_review_date(self):
        case = self.approved()
        case["review"]["date"] = "2026-02-30"
        self.assertIn("REVIEW_DATE", self.codes())

    def test_process_cycle_and_unknown_reference(self):
        self.data["processes"][0]["prerequisites"] = ["operation"]
        self.assertIn("PROCESS_CYCLE", self.codes())
        self.data["processes"][0]["prerequisites"] = ["missing"]
        self.assertIn("PROCESS_REFERENCE", self.codes())

    def test_duplicate_scenario_and_process_ids(self):
        for field in ("scenarios", "processes"):
            with self.subTest(field=field):
                self.setUp()
                self.data[field].append(copy.deepcopy(self.data[field][0]))
                self.assertEqual(validate(self.data)["status"], "ERROR")
                self.assertEqual(validate(self.data)["eligible_count"], 0)

    def test_missing_snapshot_and_unknown_assignee(self):
        case = self.approved()
        case["snapshot"]["motors"]["assignee"] = "unknown"
        self.assertIn("PROCESS_STATE", self.codes())
        del case["snapshot"]["motors"]
        self.assertIn("SNAPSHOT", self.codes())

    def test_incomplete_prerequisites(self):
        case = self.approved()
        case["snapshot"]["frame"]["state"] = "Pending"
        self.assertIn("PROCESS_ORDER", self.codes())

    def test_rework_requires_downstream_invalidation(self):
        self.data["scenarios"] = [self.data["scenarios"][4]]
        self.assertNotIn("PROCESS_ORDER", self.codes())
        self.data["scenarios"][0]["events"][1]["invalidate"] = []
        self.assertIn("PROCESS_ORDER", self.codes())

    def test_state_before_must_match(self):
        case = self.approved()
        case["events"][1]["before"] = "Pending"
        self.assertIn("TRANSITION", self.codes())

    def test_rework_cannot_invalidate_unrelated_or_unknown_process(self):
        for pid in ("controller", "unknown"):
            with self.subTest(pid=pid):
                self.setUp()
                self.data["scenarios"] = [self.data["scenarios"][4]]
                self.data["scenarios"][0]["events"][1]["invalidate"] = [pid]
                self.assertIn("INVALIDATION", self.codes())

    def test_invalid_case_cannot_enter_export_alongside_valid_case(self):
        invalid = copy.deepcopy(self.data["scenarios"][0])
        self.approved()
        invalid["id"] = "invalid"
        invalid["snapshot"]["frame"]["state"] = "Pending"
        self.data["scenarios"].append(invalid)
        result = validate(self.data)
        self.assertEqual(result["status"], "ERROR")
        self.assertEqual([s["id"] for s in result["evaluation_data"]["scenarios"]], ["S01"])

    def test_event_time_order_nonfinite_negative_and_boolean(self):
        for bad in (-1, float("nan"), float("inf"), True):
            with self.subTest(bad=bad):
                self.setUp()
                case = self.approved()
                case["events"][-1]["at_s"] = bad
                self.assertIn("EVENT_TIME", self.codes())
        self.setUp()
        case = self.approved()
        case["events"][0]["at_s"] = 1
        self.assertIn("EVENT_TIME", self.codes())

    def test_duplicate_event_and_unknown_references(self):
        case = self.approved()
        case["events"][1]["id"] = "trigger"
        case["events"][0]["process_id"] = "missing"
        case["label"]["evidence_events"] = ["missing"]
        self.assertTrue({"EVENT_ID", "TARGET", "EVIDENCE"}.issubset(self.codes()))

    def test_deadline_origin_target_and_time(self):
        for field, value, code in (("origin_event", "missing", "DEADLINE_REFERENCE"),
                                   ("target_event", "missing", "DEADLINE_REFERENCE"),
                                   ("at_s", 0, "DEADLINE_TIME"),
                                   ("at_s", 3, "DEADLINE_TIME")):
            with self.subTest(field=field, value=value):
                self.setUp()
                case = self.approved()
                case["deadline"][field] = value
                self.assertIn(code, self.codes())

    def test_recipient_action_and_rationale(self):
        case = self.approved()
        case["label"]["actions"] = []
        case["label"]["rationale"] = " "
        self.assertTrue({"ACTION_COVERAGE", "LABEL_REASON"}.issubset(self.codes()))
        case["label"]["recipients"] = ["unknown"]
        self.assertIn("RECIPIENTS", self.codes())

    def test_human_self_recipient_excluded_but_system_recipient_allowed(self):
        case = self.approved()
        case["label"]["recipients"] = ["A"]
        self.assertIn("SELF_RECIPIENT", self.codes())
        self.setUp()
        self.data["scenarios"] = [self.data["scenarios"][9]]
        self.assertNotIn("SELF_RECIPIENT", self.codes())

    def test_ambiguous_and_future_labels_never_exported_as_binary_task_labels(self):
        for index in (7, 10):
            with self.subTest(index=index):
                self.setUp()
                case = self.data["scenarios"][index]
                case["review"] = dict(status="reviewed", reviewer="test", date="2026-10-28", rationale="test")
                self.assertIn("NON_BINARY_LABEL", self.codes())
                self.assertEqual(validate(self.data)["eligible_count"], 0)

    def test_malformed_types_report_errors_instead_of_crashing(self):
        for value in (None, [], {}, {"schema_version": "1.0", "participants": [{}]}):
            with self.subTest(value=value):
                self.assertEqual(validate(value)["status"], "ERROR")
        case = self.approved()
        case["events"][0]["actor"] = []
        self.assertEqual(validate(self.data)["status"], "ERROR")

    def test_legacy_fixture_bytes_remain_pinned(self):
        expected = {
            "warning-replay.json": "5ce19cad058a6db8853b49445cc13159f54f1a337233ff6052814ab9d7605965",
            "recipient-replay.json": "22bfcf74e19cceabe375d3b37b3f7eb0d067903b1e92b333e8d540a3d84407c3",
        }
        # Normalize checkout newlines; existing C# tests assert actual policy FP/FN.
        for name, digest in expected.items():
            raw = (FIXTURE.parent / name).read_bytes()
            self.assertEqual(hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest(), digest)

    def test_cli_report_export_input_protection_and_invalid_json(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "input.json"
            report = Path(folder) / "report.json"
            output = Path(folder) / "eligible.json"
            source.write_bytes(FIXTURE.read_bytes())
            original = source.read_bytes()
            command = [sys.executable, str(SCRIPT), str(source), "--report", str(report), "--eligible-output", str(output)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["status"], "WARNING")
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["scenarios"], [])
            collision = subprocess.run([sys.executable, str(SCRIPT), str(source), "--report", str(source)], capture_output=True)
            self.assertNotEqual(collision.returncode, 0)
            self.assertEqual(source.read_bytes(), original)
            source.write_text("{invalid", encoding="utf-8")
            result = subprocess.run(command, capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["status"], "ERROR")

    def test_cli_rejects_duplicate_keys_and_nonstandard_numbers(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "input.json"
            report = Path(folder) / "report.json"
            for raw in ('{"schema_version":"1.0","schema_version":"1.0"}', '{"value":NaN}'):
                with self.subTest(raw=raw):
                    source.write_text(raw, encoding="utf-8")
                    result = subprocess.run([sys.executable, str(SCRIPT), str(source), "--report", str(report)], capture_output=True)
                    self.assertEqual(result.returncode, 1)
                    self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["issues"][0]["code"], "INPUT")


if __name__ == "__main__":
    unittest.main()
