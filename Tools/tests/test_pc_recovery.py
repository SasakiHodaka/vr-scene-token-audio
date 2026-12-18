import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pc_receiver import Receiver
from pc_recovery import RecoveryStore


def snapshot(seq, x=None):
    return dict(schema="pc-support/1", valid=True, sequence=seq, version=f"v{seq}",
                session_id="s", clock_id="c", coordinate_frame="world", at_s=float(seq),
                scene={"points": [{"name": "board", "xyz": [x if x is not None else seq, 0, 0]}]},
                rotation={}, attachments={})


class RecoveryTests(unittest.TestCase):
    def test_strict_receiver_resume(self):
        with tempfile.TemporaryDirectory() as d:
            store = RecoveryStore(Path(d)/"journal.jsonl")
            rows = [store.save(snapshot(n)) for n in (1,2,3)]
            receiver = Receiver(strict_history=True)
            receiver.receive(rows[0])
            with self.assertRaises(ValueError):
                receiver.receive(rows[2])
            with self.assertRaises(ValueError):
                store.resume(dict(receiver.checkpoint(),version="old"))
            with self.assertRaises(ValueError):
                store.recover(receiver,2)
            self.assertEqual(len(store.recover(receiver,1)),2)
            self.assertEqual(store.resume(receiver.checkpoint()),[])

    def test_missing_journal_row_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"journal.jsonl"
            store = RecoveryStore(path)
            row = store.save(snapshot(1))
            row["snapshot"]["sequence"] = 100
            self.assertEqual(store.pending_after(0)[0]["snapshot"]["sequence"],1)
            with self.assertRaises(ValueError):
                store.save(snapshot(1))
            path.write_text(json.dumps(dict(number=2,snapshot=snapshot(2)))+"\n")
            with self.assertRaises(ValueError):
                RecoveryStore(path)

    def test_normal_and_final_delivery_loss_recover(self):
        with tempfile.TemporaryDirectory() as d:
            store = RecoveryStore(Path(d) / "journal.jsonl")
            receiver = Receiver()
            a = store.save(snapshot(1)); self.assertEqual(receiver.receive(a)["sequence"], 1)
            b = store.save(snapshot(2, 9))  # final update lost on connection
            recovered = store.recover(receiver, 1)
            self.assertEqual(recovered[-1]["state"]["positions"]["board"][0], 9)
            self.assertEqual(receiver.token["sequence"], 2)

    def test_intermediate_and_latest_loss_replay_all_in_order(self):
        with tempfile.TemporaryDirectory() as d:
            store = RecoveryStore(Path(d) / "journal.jsonl")
            receiver = Receiver()
            first = store.save(snapshot(1)); receiver.receive(first)
            store.save(snapshot(2)); store.save(snapshot(3, 33))
            rows = store.recover(receiver, 1)
            self.assertEqual([r["sequence"] for r in rows], [2, 3])
            self.assertEqual(receiver.state["positions"]["board"], [33, 0, 0])
            self.assertEqual(rows[-1]["missing_deliveries"], 0)

    def test_reject_rollback_and_checkpoint_ahead(self):
        with tempfile.TemporaryDirectory() as d:
            store = RecoveryStore(Path(d) / "journal.jsonl")
            receiver = Receiver()
            receiver.receive(store.save(snapshot(2)))
            with self.assertRaises(ValueError):
                receiver.receive({"schema": "pc-delivery/1", "number": 1, "snapshot": snapshot(1)})
            with self.assertRaises(ValueError):
                store.pending_after(4)

    def test_journal_survives_process_restart(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "journal.jsonl"
            a = RecoveryStore(path); a.save(snapshot(1)); a.save(snapshot(2))
            b = RecoveryStore(path)
            self.assertEqual(len(b.pending_after(0)), 2)

    def test_diagnostic_replay_cli_emits_validated_state_and_journal_digest(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"journal.jsonl"
            store=RecoveryStore(path)
            store.save(snapshot(1));store.save(snapshot(2,9))
            command=[sys.executable,str(Path(__file__).resolve().parents[1]/"pc_recovery.py"),
                     str(path),"--include-state"]
            result=subprocess.run(command,capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            report=json.loads(result.stdout)
            self.assertEqual(report["schema"],"pc-delivery-replay/1")
            self.assertEqual(report["integrity"],"validated")
            self.assertEqual(report["delivery_count"],2)
            self.assertEqual(report["replayed_count"],2)
            self.assertEqual(len(report["journal_sha256"]),64)
            self.assertEqual(report["checkpoint"]["received"],2)
            self.assertEqual(report["restored_state"]["positions"]["board"],[9,0,0])
            self.assertIn("not inferred",report["source_provenance"])
            original=path.read_bytes()
            overwrite=subprocess.run(command+["--output",str(path)],capture_output=True,text=True,timeout=10)
            self.assertEqual(overwrite.returncode,2)
            self.assertEqual(path.read_bytes(),original)


if __name__ == "__main__":
    unittest.main()
