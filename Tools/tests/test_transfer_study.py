import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import transfer_study as study


class TransferChecks(unittest.TestCase):
    def setUp(self):
        self.cases = json.loads((study.DATA/"cases.json").read_bytes())
        self.gold = json.loads((study.DATA/"answers.json").read_bytes())

    def test_pairing_and_isolation(self):
        self.assertEqual(len(self.cases),16)
        self.assertEqual({c["id"] for c in self.cases}, set(self.gold))
        for c in self.cases:
            self.assertNotIn("outcome",c)
            for m in study.PROFILES:
                self.assertEqual(study.project(c,m),study.project(dict(c,outcome=True),m))

    def test_refusal(self):
        c = self.cases[0]
        for mode, unavailable in (("unordered","first last"), ("intervals","start"),
                                  ("no_time","pause offer start"), ("no_counts","grabs"),
                                  ("no_socket","near outcome"), ("no_yaw","yaw"),
                                  ("endpoint","speed"), ("last_speech","referent"),
                                  ("no_support","advised offer")):
            answers = study.exchange(c,mode)[0]
            for key in unavailable.split():
                self.assertNotIn(key, answers)

    def test_projection_and_fetch(self):
        for c in self.cases:
            base = study.exchange(c,"full")[0]
            for key, value in self.gold[c["id"]].items():
                if key != "outcome":
                    self.assertEqual(study.mark(base[key],value),"correct")
            for m in ("summary","velocity","fetch"):
                answer, _, extra = study.exchange(c,m)
                self.assertEqual(answer,base)
                self.assertEqual(extra>0,m=="fetch")

    def test_threshold_and_types(self):
        self.assertTrue(study.exchange(self.cases[0],"intervals")[0]["pause"])
        self.assertFalse(study.exchange(self.cases[1],"intervals")[0]["pause"])
        self.assertEqual(study.mark(True,1),"wrong")
        self.assertEqual(study.mark(None,False),"missing")
