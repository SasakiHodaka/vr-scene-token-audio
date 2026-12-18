import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import plan_agent_reviews as planner


class PlanTests(unittest.TestCase):
    def test_changed_method_only(self):
        old = "class App:\n    @staticmethod\n    def f(): return 1\n    def g(self): pass\n"
        for text in (old.replace("staticmethod", "classmethod"), old.replace("1", "2")):
            selected, gaps = planner.changes(old, text)
            self.assertEqual(selected, {"App.f": len(planner.team.scope(text, "App.f").encode())})
            self.assertFalse(gaps)

    def test_gap_coverage(self):
        for old, new in [("def f(): pass", ""), ("import os", "import json"),
                         ("", "def f(): pass\ndef f(): pass"),
                         ("", "def f(): return '" + "x"*12000 + "'"),
                         ("", "class A:\n    def f(self): pass\nclass A: pass")]:
            symbols, gaps = planner.changes(old, new)
            self.assertFalse(symbols)
            self.assertTrue(gaps)

    def test_nested_change_reviews_host(self):
        text = "async def f():\n    def nested(): return 1\n    return nested()"
        self.assertEqual(list(planner.changes(text, text.replace("1", "0"))[0]), ["f"])

    def test_budget_blocks_before_inference(self):
        with patch.object(planner.team, "doctor") as doctor, self.assertRaises(ValueError):
            planner.run({"Tools/demo.py": dict(symbols={"a": 1, "b": 2})}, 1)
        doctor.assert_not_called()

    def test_git_worktree(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(planner.team, "ROOT", Path(tmp)):
            path = Path(tmp) / "Tools"
            path.mkdir()
            f = path / "demo.py"
            f.write_text("def f(): pass\ndef g(): return 0\n")
            planner.git("init", "-q")
            planner.git("add", "Tools")
            planner.git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "commit", "--no-gpg-sign", "-qm", "test")
            f.write_text("def f(): pass\ndef g(): return 1\n")
            (path/"new.py").write_text("def h(): pass\n")
            (path/"many.py").write_text("def a(): pass\ndef b(): pass\n")
            result = planner.plan([])
            self.assertEqual(result["Tools/many.py"]["review_scope"], "file")
            self.assertEqual(result["Tools/demo.py"]["review_scope"], "definitions")
            self.assertEqual(list(result["Tools/demo.py"]["symbols"]), ["g"])
            self.assertEqual(list(result["Tools/new.py"]["symbols"]), ["h"])

    def test_dispatch_selects_only_changed_method(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(planner.team, "ROOT", Path(tmp)), patch.object(
                planner.team, "LOGS", Path(tmp)/"logs"), patch.object(planner.team, "doctor", return_value={}), patch.object(
                planner.team, "ask", return_value=dict(answer=dict(verdict="pass", reason="ok"), input_tokens=12)) as ask:
            (Path(tmp)/"Tools").mkdir()
            name = "Tools/test.py"
            (Path(tmp)/name).write_text("def f(): pass\ndef g(): pass\n")
            _, digest = planner.team.source(name)
            self.assertEqual(planner.run({name: dict(symbols={"g": 14}, sha256=digest)}, 1), 0)
            self.assertEqual(ask.call_args.args[2]["source"], "def g(): pass\n")
