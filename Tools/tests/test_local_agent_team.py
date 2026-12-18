import sys
import tempfile
from threading import Event, Timer
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import local_agent_team as team


class TeamTests(unittest.TestCase):
    def test_http_request_closes_connection_when_cancelled(self):
        closed = Event()

        class BlockingConnection:
            def __init__(self, *args, **kwargs):
                pass

            def request(self, *args, **kwargs):
                pass

            def getresponse(self):
                if not closed.wait(2):
                    raise AssertionError("cancel did not close the blocked HTTP connection")
                raise OSError("connection closed")

            def close(self):
                closed.set()

        cancel_event = Event()
        with patch.object(team, "HTTPConnection", BlockingConnection):
            Timer(.05, cancel_event.set).start()
            with self.assertRaisesRegex(OSError, "connection closed"):
                team.request("/api/chat", {}, cancel_event=cancel_event)
        self.assertTrue(closed.is_set())

    def test_scope(self):
        for name in ("Tools/../secret.py", "docs/data.py", "Tools/.env", "C:/Tools/data.py"):
            with self.assertRaises(ValueError):
                team.source(name)

    def test_edit_constraints(self):
        for old, new in [("x", "y"), ("missing", "a"), ("=", "="), ("=", "("), ("", "foo")]:
            with self.assertRaises((ValueError, SyntaxError)):
                team.edit("x=x", dict(old=old, new=new))

    def test_verify(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(team, "ROOT", Path(tmp)):
            root = Path(tmp)
            (root / "Tools").mkdir()
            path = root / "Tools/demo.py"
            path.write_bytes(b"x=1")
            original, digest = team.source("Tools/demo.py")
            answers = [dict(answer=dict(old="1", new="2")),
                       dict(answer=dict(verdict="pass", reason="OK"))]
            with patch.object(team, "ask", side_effect=answers):
                state = team.task(root/"1", "Tools/demo.py", original, "change", "propose", digest)
            self.assertEqual(state, "pending_human")
            self.assertEqual(path.read_bytes(), b"x=1")
            self.assertIn("+x=2", team.verify(root/"1"))
            (root/"1"/"proposal.diff").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Diff mismatch"):
                team.verify(root/"1")
            path.write_bytes(b"x=3")
            with self.assertRaisesRegex(ValueError, "Stale"):
                team.verify(root/"1")

    def test_revise_blocks_verification(self):
        answers = [dict(answer=dict(old="1", new="2")),
                   dict(answer=dict(verdict="revise", reason="Incorrect"))]
        with tempfile.TemporaryDirectory() as tmp, patch.object(team, "ask", side_effect=answers):
            folder = Path(tmp)/"1"
            state = team.task(folder, "Tools/demo.py", "x=1", "change", "propose")
            self.assertEqual(state, "revise")
            with self.assertRaises(ValueError):
                team.verify(folder)

    def test_scoped_edits(self):
        text = "import os\nclass C:\n    @staticmethod\n    def f():\n        return 1\n"
        self.assertTrue(team.scope(text, "C.f").startswith("    @staticmethod"))
        self.assertNotIn("import os", team.scope(text, "C.f"))
        with self.assertRaises(ValueError):
            team.scope(text + text, "C")
        for old, new in [("import os", "import sys"), ("class C:", "'wrong place'\nclass C:")]:
            with self.assertRaises(ValueError):
                team.checked_edit(text, dict(old=old, new=new), "C")
        self.assertIn("return 2", team.checked_edit(text, dict(old="return 1", new="return 2"), "C.f"))

    def test_docstring_placement(self):
        text = "class C:\n    @staticmethod\n    def f():\n        return 1\n"
        for symbol in ("C", "C.f"):
            change = dict(sentence='Count "bytes".')
            updated = team.checked_edit(text, change, symbol, True)
            self.assertEqual(team.ast.get_docstring(team.definition(updated, symbol)), change["sentence"])
            with self.assertRaises(ValueError):
                team.checked_edit(updated, change, symbol, True)
        with self.assertRaises(ValueError):
            team.checked_edit(text, dict(sentence="bad\ncode"), "C", True)

    def test_cache_invalidation(self):
        response = dict(message=dict(content='{"reason":"ok"}'), prompt_eval_count=9, eval_count=3)
        with tempfile.TemporaryDirectory() as tmp, patch.object(team, "LOGS", Path(tmp)), patch.object(
                team, "request", return_value=response) as request:
            def ask(text="one", model="v1", fresh=False):
                return team.ask("review", "check", {"source":text}, {"reason":{"type":"string"}},
                                {"review":model}, fresh)
            self.assertFalse(ask()["cached"])
            self.assertEqual(ask()["reused_tokens"], 12)
            self.assertEqual(ask()["input_tokens"], 0)
            self.assertFalse(ask(fresh=True)["cached"])
            self.assertFalse(ask("two")["cached"])
            self.assertFalse(ask(model="v2")["cached"])
            self.assertEqual(request.call_count, 4)

    def test_large_file_requires_scope(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(team, "ROOT", Path(tmp)):
            path = Path(tmp)/"Tools"
            path.mkdir()
            (path/"demo.py").write_text("#"*13000+"\ndef f():\n    pass\n")
            with self.assertRaises(ValueError):
                team.source("Tools/demo.py")
            content, _ = team.source("Tools/demo.py", "f")
            self.assertEqual(team.scope(content, "f"), "def f():\n    pass\n")

    def test_truncated_response_is_metered(self):
        response = dict(done_reason="length", prompt_eval_count=101, eval_count=700)
        with tempfile.TemporaryDirectory() as tmp, patch.object(team, "request", return_value=response):
            folder = Path(tmp)/"1"
            self.assertEqual(team.task(folder, "demo.py", "x=1", "check", "review"), "failed")
            status = team.json.loads((folder/"status.json").read_text())
            self.assertEqual(status["failed_usage"], dict(input_tokens=101, output_tokens=700))
