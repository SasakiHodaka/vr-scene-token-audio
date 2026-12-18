import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pc_support_loop import capture,study


class ClockChecks(unittest.TestCase):
    def test_bad_time(self):
        for bad in (float("nan"),float("inf"),-float("inf")):
            rows=study.Trial("clock").observations
            rows[-1]["observed_at_s"]=bad
            with self.assertRaisesRegex(ValueError,"Inconsistent observation stream"):
                capture(rows)

    def test_good_time(self):
        rows=study.Trial("clock").observations
        self.assertEqual(capture(rows)["sequence"],len(rows))
