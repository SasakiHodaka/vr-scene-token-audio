import unittest
from pathlib import Path
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import study_task_information as study


class ReworkCompositionTests(unittest.TestCase):
    def trial(self, case):
        d=study.json.loads((study.ROOT/"docs/pc-rework-protocol.json").read_text(encoding="utf-8-sig"))
        trial=study.Trial("dev")
        for cmd in d["start"]+d["branches"][case]+d["finish"]:
            trial.command(cmd)
        return trial

    def test_deterministic_and_reset(self):
        a=self.trial("d")
        self.assertEqual(a.observations,self.trial("d").observations)
        with self.assertRaises(ValueError):
            a.command("grab upper-board")
        self.assertFalse(study.Trial("new").installed)
        self.assertEqual(len(a.installed),2)

    def test_held_required(self):
        bench=study.Trial("invalid")
        for cmd in ("end","release","mount board-slot","detach magnetic-leg","rotate 90","wait -10"):
            with self.assertRaises(ValueError):
                bench.command(cmd)

    def test_no_history_does_not_mean_negative(self):
        rows=self.trial("b").observations
        packet=study.produce(rows,{})
        for field in ("rejected","pause","detached"):
            self.assertNotIn(field,study.decode(study.project(rows,packet,"state")))
        rows[1]["kind"]="gap"
        self.assertNotIn("history",study.project(rows,packet,"summary"))

    def test_summary_not_general_history(self):
        for case,n in [("a",4),("e",5)]:
            rows=self.trial(case).observations
            packet=study.produce(rows,{})
            def answers(profile):
                return study.decode(study.project(rows,packet,profile))
            self.assertNotIn("grabs",answers("summary"))
            self.assertEqual(answers("history")["grabs"],n)
            self.assertEqual(answers("history"),answers("summary_count"))

    def test_orientation_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/"test"
            self.trial("c").save(folder)
            packet=study.produce(study.read_observations(folder/"observations.jsonl"),{})
            frame=study.replay.project(study.export_frame(packet,packet["tokens"][-1]))
            self.assertEqual(len(frame["points"]),2)
            for point in frame["points"]:
                self.assertAlmostEqual(point["direction"]["vector"][0],1)
