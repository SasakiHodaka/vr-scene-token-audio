import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

PATH=Path(__file__).parents[1]/"research_runner.py"
spec=importlib.util.spec_from_file_location("research_runner",PATH)
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)


class RunnerStateTests(unittest.TestCase):
    def test_thresholds_and_monotone_stage(self):
        expected=[(100,0,0),(85,0,1),(70,1,1),(35,1,2),(34,2,2),(10,2,None),(9,2,None)]
        for remaining,current,want in expected:
            self.assertEqual(runner.stage_for(remaining,100,current),want)
        self.assertIsNone(runner.stage_for(60,0,0))

    def test_state_atomic_roundtrip_and_resume(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"state.json"
            state=dict(stage=1,completed=["a"],unresolved=[],thread_id="thread",
                       period_reset=100,started_at="t",current_task="b")
            runner.atomic_json(p,state)
            loaded=runner.load_state(p)
            self.assertEqual(loaded["thread_id"],"thread")
            recovered=runner.recover_interrupted(loaded)
            self.assertNotIn("current_task",recovered)
            self.assertEqual(recovered["unresolved"][0]["task"],"b")

    def test_rollover_resets_phase_and_never_autoruns_completed(self):
        s=dict(stage=2,completed=["a"],unresolved=[],thread_id="t",
               period_reset=1,started_at="old")
        result=runner.rollover(s,dict(primary_reset=2))
        self.assertEqual(result["stage"],2)
        self.assertEqual(result["completed"],["a"])
        self.assertEqual(result["thread_id"],"t")
        self.assertTrue(result["reset_detected"])

    def test_dry_run_manifest_is_explicit_and_finite(self):
        import json
        tasks=json.loads(runner.TASK_PATH.read_bytes())
        self.assertEqual(len({t["id"] for t in tasks}),len(tasks))
        self.assertTrue(runner.valid_task_manifest(tasks))
        self.assertTrue(any(t.get("kind")=="python" for t in tasks))

    def test_turn_text_and_missing_model_are_not_invented(self):
        turn={"items":[{"type":"agentMessage","text":"done"}],"model":None}
        self.assertEqual(runner.turn_text(turn),"done")
        self.assertIsNone(turn["model"])

    def test_manifest_accepts_fixed_local_task_and_rejects_duplicate_ids(self):
        self.assertTrue(runner.valid_task_manifest([
            {"id":"pilot","kind":"python","script":"Tools/research_task_order_ablation.py"},
            {"id":"review","context":["RESEARCH.md"],"prompt":"review"},
        ]))
        self.assertFalse(runner.valid_task_manifest([
            {"id":"same","kind":"python","script":"Tools/research_task_order_ablation.py"},
            {"id":"same","context":[],"prompt":"review"},
        ]))

    def test_local_script_allowlist_and_execution(self):
        task={"id":"pilot","kind":"python","script":"Tools/research_task_order_ablation.py"}
        with patch.object(runner.subprocess,"run",return_value=SimpleNamespace(
                returncode=0,stdout="ok",stderr="")) as run:
            result=runner.run_local_task(task)
        self.assertEqual(result["returncode"],0)
        self.assertEqual(result["execution"],"local-python")
        self.assertFalse(run.call_args.kwargs["shell"])
        with self.assertRaises(ValueError):
            runner.run_local_task({**task,"script":"Tools/scene_quota.py"})
