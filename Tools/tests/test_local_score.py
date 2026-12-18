import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from e1_pc import score


class ScoreChecks(unittest.TestCase):
    def test_distinguish_counts_and_flags(self):
        for actual,expected in [(0,False),(True,1),(False,0),(1,True)]:
            self.assertEqual(score({"x":actual},{"x":expected}),{"wrong":1})

    def test_values(self):
        self.assertEqual(score(dict(a=True,b=2.0),dict(a=True,b=2,c=False)),dict(correct=2,missing=1))
