import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import e1_pc as pc
import scene_token_live_preview as live
from scene_token_window_delta import encode_window, decode_window


def load(name):
    return json.loads((pc.DOCS / name).read_text(encoding="utf-8-sig"))


class PilotChecks(unittest.TestCase):
    def test_balanced_design(self):
        cases = list(pc.cases())
        self.assertEqual(cases, list(pc.cases()))
        self.assertEqual(len(cases), 64)
        for start in (0, 32):
            self.assertEqual(len({case[0] for case in cases[start:start+32]}), 32)

    def test_unknown_is_not_negative(self):
        self.assertEqual(pc.score({"a": False, "c": True}, dict(a=False, b=False, c=False)),
                         dict(correct=1, missing=1, wrong=1))
        self.assertNotIn("board_grabs", pc.answers({"history": dict(
            rejected=[], detach=[], pauses=[], grab_count=5)}))

    def test_counts_from_raw_observations(self):
        protocol = load("pc-rework-protocol.json")
        shared = load("pc-rework-answers.json")["shared"]
        for case in pc.cases():
            commands, expected = pc.scenario(case, protocol, shared)
            rows = pc.replay("audit", commands)
            grabs = [r["object_id"] for r in rows if r.get("action") == "grab"]
            self.assertEqual(expected["counts"], dict(grabs=len(grabs), board_grabs=grabs.count("upper-board")))
            self.assertEqual(rows[-1]["kind"], "session_end")

    def test_split_and_recover(self):
        protocol = load("pc-rework-protocol.json")
        for name, branch in protocol["branches"].items():
            rows = pc.replay("workbench-" + name, protocol["start"] + branch + protocol["finish"])
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "input.jsonl"
                raw = b"".join(pc.study.encode(r) + b"\n" for r in rows)
                path.write_bytes(raw)
                baseline = list(live.publication_frames(path, {}, True, True, event_driven=True))
                path.write_bytes(b"")
                chunks = iter(raw[i:i+257] for i in range(0, len(raw), 257))

                def append(_):
                    with path.open("ab") as stream:
                        stream.write(next(chunks))

                with patch.object(live, "sleep", append):
                    frames = [f for _, f in live.publication_frames(
                        path, {}, True, True, event_driven=True, burst_ms=5)]
                self.assertEqual([e for f in frames for e in f["events"]], rows)
                self.assertEqual(frames[-1]["snapshot"], baseline[-1][1]["snapshot"])
                windows = [encode_window(f, frames[i-1] if i % 4 else None, delta=True)
                           for i, f in enumerate(frames)]
                for i, window in enumerate(windows):
                    previous = frames[i-1] if i else None
                    self.assertEqual(decode_window(window, previous), frames[i])
                    if i % 4:
                        with self.assertRaises(ValueError):
                            decode_window(window, frames[i-2] if i >= 2 else None)
                        with self.assertRaises(ValueError):
                            decode_window(window, frames[i])
                for lost in range(len(windows)):
                    restored = None
                    for i, window in enumerate(windows):
                        if i == lost or (i > lost and restored is None and window["delta"]):
                            restored = None
                            continue
                        restored = decode_window(window, restored)
                        self.assertEqual(restored, frames[i])
                    if lost >= (len(windows)-1)//4*4:
                        self.assertIsNone(restored)
                    else:
                        self.assertEqual(restored, frames[-1])
