import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
from time import monotonic,sleep
from threading import Thread

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pc_support_loop as loop
import pc_live_context as context
import pc_phase4_study as probes


class ContextChecks(unittest.TestCase):
    def session(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.app=loop.Session(Path(d.name)/"run",lambda fact:"check_socket")
        self.app.start()
        self.addCleanup(self.app.stop)
        self.app.send(self.app.trial.observations)
        return self.app

    def test_notification_and_no_unchanged_token(self):
        app=self.session()
        state=app.request("state",{})
        replies=[]
        def wait():
            replies.append(app.request("state",dict(rev=state["rev"],version=app.version)))
        worker=Thread(target=wait)
        worker.start()
        app.request("decision",dict(action="direct",text="manual",version=app.version))
        worker.join(4)
        self.assertIsNone(replies[0]["token"])
        self.assertEqual(replies[0]["hint"]["text"],"manual")

    def test_burst(self):
        app=self.session()
        app.trial.command("grab magnetic-leg")
        for _ in range(100):
            app.trial.command("mount board-slot")
        app.trial.command("move 0 0 1")
        app.send(app.trial.observations)
        state=app.request("state",dict(since=6))
        rejected=[x[1] for x in state["token"]["changes"] if x[2]=="attachment_rejected"]
        self.assertEqual(len(set(rejected)),100)
        self.assertEqual(state["fact"]["evidence"],rejected[-1:])
        app.trial.command("mount leg-socket")
        app.send(app.trial.observations)
        catchup=app.request("state",dict(since=6))
        self.assertIsNone(catchup["fact"])
        self.assertEqual(len([x for x in catchup["backlog"] if x[2]=="attachment_rejected"]),100)

    def test_tracking_expiry(self):
        trial=loop.study.Trial("demo")
        context.demo_pose(trial)
        self.assertEqual(set(loop.capture(trial.observations)["tracking"]),{"head","left","right"})
        trial.command("grab magnetic-leg")
        self.assertFalse(context.tracking(trial.observations))

    def test_tracking_frame(self):
        origin=dict(position=dict(x=1,y=2,z=3),rotation=dict(x=0,y=1,z=0,w=0))
        hand=dict(position=dict(x=.5,y=0,z=.25),rotation=dict(x=0,y=0,z=0,w=1),frame="xr_tracking_origin")
        def row(action,pose,seq):
            return dict(action=action,sequence=seq,subject_id="right",kind="native",known=True,event_id=str(seq),
                        observed_at_s=1,coordinate_frame="unity_world",evidence_note=json.dumps(pose))
        sample=row("hand_pose",hand,2)
        self.assertEqual(context.tracking([sample]),{})
        result=context.tracking([row("xr_origin_world",origin,1),sample])
        self.assertEqual(result["right"]["xyz"],[.5,2,2.75])

    def test_target_and_history(self):
        app=self.session()
        self.assertIsNone(context.subject("これは？"))
        self.assertIsNone(context.subject("脚と上板"))
        app.trial.command("grab magnetic-leg")
        app.trial.command("ask 脚を何回つかんだ？")
        app.send(app.trial.observations)
        end=monotonic()+3
        while not app.candidate and monotonic()<end:
            sleep(.01)
        self.assertIn("1回",app.candidate["text"])
        hint=app.request("decision",dict(action="approve",version=app.version))["hint"]
        self.assertIn(app.trial.observations[6]["event_id"],hint["evidence"])

    def test_disabling_asr_discards_unfinished_utterance(self):
        app=self.session()
        msg=dict(role="learner",version=app.version,pcm="AAA=",asr=True)
        app.request("voice",msg)
        self.assertIn("learner",app.voice.clips)
        app.request("voice",dict(msg,asr=False,end=True,pcm=""))
        self.assertNotIn("learner",app.voice.clips)

    def test_pcm_duplex(self):
        app=self.session()
        for role,other in (("coach","learner"),("learner","coach")):
            raw=base64.b64encode(bytes(range(100))).decode()
            packet=dict(role=role,pcm=raw,version=app.version,part="upper-board")
            app.request("voice",packet)
            reply=app.request("listen",dict(role=other))
            self.assertEqual(reply["xyz"],[1,0,1])
            self.assertEqual(reply["pcm"],raw)
            for bad in (dict(part="unknown"),dict(version="stale"),dict(pcm="!")):
                with self.assertRaises(ValueError):
                    app.request("voice",dict(packet,**bad))

    def test_prefix_and_holdout(self):
        report=probes.forecast_probe()
        self.assertEqual(report["counts"]["next_action_eligible"],84)
        self.assertEqual(probes.synthetic_learning()["pooled"]["counts"]["support_needed"]["abstained"],2)

    def test_injected_wrong_targets(self):
        records=probes.fault_probe()
        self.assertEqual(sum(r["wrong"] for r in records),6)
        self.assertTrue(all(r["evidence"]["action"]=="attach" for r in records))
        self.assertEqual(len(set(r["predicted"] for r in records)),1)

    def test_on_demand(self):
        data=probes.accounting()
        self.assertTrue(all(r["answers_match"] for r in data))
        self.assertLess(data[1]["requested"],data[1]["always"])
        self.assertGreater(data[-1]["requested"],data[-1]["always"])
