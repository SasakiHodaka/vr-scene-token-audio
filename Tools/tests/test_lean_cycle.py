import sys
import unittest
from datetime import timedelta
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import lean_cycle as cycle


class BudgetTests(unittest.TestCase):
    start=cycle.usage.iso("2026-12-14T04:54:35Z")

    def result(self, pairs):
        def sample(minutes,points):
            data={k:0 for k in cycle.usage.TOKENS}
            data.update(primary=points,secondary=10)
            return self.start+timedelta(minutes=minutes),data,dict(primary=("codex",300,2000000000),secondary=None)
        return cycle.budget([sample(*p) for p in pairs],self.start)

    def test_target(self):
        r=self.result([(0,50),(15,56.25),(30,62.5),(60,75),(120,100)])
        self.assertTrue(all(c["within_budget"] for c in r["checkpoints"].values()))

    def test_remaining(self):
        r=self.result([(0,63),(15,68)])
        self.assertEqual(r["checkpoints"][15]["adjusted"],4.625)
        self.assertEqual(r["status"],"local_only")
        self.assertFalse(r["checkpoints"][15]["within_budget"])

    def test_gap_or_reset(self):
        for pairs in [[(0,50)],[(0,50),(18,51)],[(0,50),(15,2)]]:
            self.assertIsNone(self.result(pairs)["checkpoints"][15]["within_budget"])
