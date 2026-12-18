import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scene_token_bursts import groups, merge
import scene_token_live_preview as preview
from study_event_bursts import INPUTS


def frames(kinds,times):
    return [dict(index=1,update_sequence=i,at_s=t,events=[dict(kind=k,sequence=i)])
            for i,(k,t) in enumerate(zip(kinds,times),1)]


class BurstTests(unittest.TestCase):
    def test_fixed_deadline(self):
        data=frames(["relation"]*4,[.3,.31,.34,.35])
        self.assertEqual([len(g) for g,_ in groups(data,50)],[3,1])

    def test_urgent_and_gap(self):
        data=frames(["relation","operation","process","gap","speech"],[0,.001,.002,.003,.004])
        batches=list(groups(data,5))
        self.assertEqual([len(g) for g,_ in batches],[2,1,1,1])
        self.assertEqual(batches[0][1],.001)
        self.assertEqual([e["sequence"] for e in merge(batches[0][0],1)["events"]],[1,2])

    def test_split_reads(self):
        data=frames(["relation"]*4,[0,.001,.002,.003])
        with tempfile.TemporaryDirectory() as tmp,patch.object(preview,"LiveWindows") as windows,patch.object(preview,"sleep"):
            path=Path(tmp)/"empty"
            path.touch()
            batches=iter([data[:2],data[2:]])
            def read(stream):
                batch=next(batches)
                windows.return_value.closed=batch[-1]["update_sequence"]==4
                return batch
            windows.return_value.closed=False
            windows.return_value.read.side_effect=read
            result=list(preview.publication_frames(path,{},True,True,event_driven=True,burst_ms=5))
            self.assertEqual([f["update_sequence"] for _,f in result],[1,2])
            self.assertEqual([len(f["events"]) for _,f in result],[2,2])

    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            list(preview.publication_frames(None,{},False,burst_ms=5))
