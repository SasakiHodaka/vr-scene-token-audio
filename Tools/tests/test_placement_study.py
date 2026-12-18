import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import placement_study as study


CASE = {"id":"toy-1","task":"place","attention":"a",
        "ops":[[0,"grab","a"],[2,"place","a"],[14,"release","b"]],
        "objects":[["a",0,0,0,0,"socket"],["b",1,0,0,90,""]],
        "speech":[["a","これはどこに置く？"],["b","こちらの向き？"]],"helped":[]}
GOLD = {"toy-1":{"last":"b","second":"a","pause":True,"referent":"b","destination":"","offer":True}}


class PlacementStudyTests(unittest.TestCase):
    def test_projection_and_exchange(self):
        self.assertEqual(study.exchange(CASE,"full")[0]["last"],"b")
        self.assertTrue(study.exchange(CASE,"summary")[0]["pause"])
        self.assertNotIn("second",study.exchange(CASE,"summary")[0])
        self.assertEqual(study.exchange(CASE,"fetch")[0],GOLD["toy-1"])
        self.assertEqual(study.exchange(CASE,"fetch")[0]["referent"],"b")

    def test_evaluation_pairing_and_scores(self):
        rows=study.deterministic([CASE]); report=study.evaluate([CASE],rows,GOLD)
        self.assertEqual(report["cases"],1)
        self.assertEqual(report["totals"]["full"]["last_correct"],1)

    def test_invalid_referent_object_rejected(self):
        bad={**CASE,"attention":"missing"}
        with self.assertRaises(ValueError): study.project(bad,"full")

    def test_pronoun_is_not_operation_or_attention(self):
        c = dict(CASE,speech=[["a","部品A"],["","それ"]],attention="b",helped=["a"],
                 ops=CASE["ops"]+[[15,"place","b"]])
        a = study.exchange(c,"full")[0]
        self.assertEqual((a["referent"],a["second"],a["destination"],a["offer"]),("a","a","socket",False))
        self.assertEqual(a,study.exchange(c,"fetch")[0])


if __name__=="__main__": unittest.main()
