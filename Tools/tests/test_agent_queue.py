import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import agent_queue as q
import agent_exchange as exchange


class QueueTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"batch"

    def test_invalid_graph(self):
        for ids in (["b"],["a"]):
            with self.assertRaises(ValueError):
                q.init(self.root,[dict(id="a",fixture="sum",after=ids)])

    def test_crashed_claim_recovered_by_new_process(self):
        q.init(self.root,[dict(id="a",fixture="sum"),dict(id="b",fixture="product",after=["a"])])
        subprocess.check_call([sys.executable,"-B","-c",
            "import agent_queue as q,sys;assert q.claim(q.Path(sys.argv[1]))",str(self.root)],
            cwd=Path(q.__file__).parent)
        before=q.status(self.root)["jobs"][0]
        self.assertIsNone(q.claim(self.root))
        with patch.object(q.time,"time",return_value=before["expires"]+1):
            _,new,tries=q.claim(self.root)
            self.assertEqual(tries,2)
            with self.assertRaises(RuntimeError):
                q.finish(self.root,before["owner"],"done",None,{})
            q.finish(self.root,new,"failed","stop",{})
        self.assertIsNone(q.claim(self.root))
        self.assertEqual(q.status(self.root)["jobs"][1]["waiting_for"],["a"])

    def test_retry_cap(self):
        q.init(self.root,[dict(id="a",fixture="sum")])
        with patch.object(q.team,"doctor",side_effect=ValueError("offline")):
            q.worker(self.root)
        summary=q.status(self.root)
        self.assertEqual(summary["jobs"][0]["state"],"failed")
        self.assertEqual(len(summary["attempts"]),2)

    def test_handoff_review_and_scope(self):
        with patch.object(q.team,"ROOT",self.root.parent):
            file=self.root.parent/"Tools/example.py"
            file.parent.mkdir()
            file.write_text("def f(): return 1\n")
            q.init(self.root,[dict(id="a",file="Tools/example.py",goal="check",mode="review",difficulty="expert"),
                              dict(id="b",fixture="sum",after=["a"])])
            self.assertIsNone(q.claim(self.root))
            q.decision(self.root,"a",False)
            with patch.object(q.team,"doctor",return_value={}),patch.object(q.team,"ask",
                      return_value={"answer":{"verdict":"pass","reason":"ok"},"model":"mock"}):
                q.worker(self.root)
            row=q.status(self.root)["jobs"][0]
            self.assertEqual(row["state"],"pending_human")
            self.assertIsNone(q.claim(self.root))
            bad=self.root/row["owner"]/"tree"/"unrelated.py"
            bad.write_text("unexpected")
            with self.assertRaises(ValueError):
                q.decision(self.root,"a",True)
            bad.unlink()
            q.decision(self.root,"a",True)
            self.assertEqual(q.claim(self.root)[0]["id"],"b")

    def test_exchange_never_runs_code(self):
        for provider in ("gemini","claude"):
            with self.assertRaises(KeyError):
                exchange.packet(provider,"Tools/demo.py")
            for text,expected in ((q.fixture("sum",True),True),(q.fixture("sum"),False),("raise Exception()",False)):
                reply={"content":[{"text":text}],"candidates":[{"content":{"parts":[{"text":text}]}}]}
                self.assertEqual(exchange.score(provider,"sum",reply)["passed"],expected)
