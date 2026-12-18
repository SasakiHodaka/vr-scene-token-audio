"""Replay-only study of bounded coalescing with immediate work operations."""
from pathlib import Path
import hashlib
import json
from unittest.mock import patch
from datetime import datetime

import scene_token_live_preview as live
from scene_token_bursts import URGENT, groups, merge
from compare_preview_http import measure

ROOT = Path(__file__).resolve().parents[1]
INPUTS = {"drone": ROOT/"SceneTokenLogs/unity-observation-automation-v1-final/source-observations.jsonl",
          "panel": ROOT/"docs/fixtures/unity-observation-v1/panel-holdout/observations.jsonl"}


def schedule(frames, delay_ms, preserve=False):
    if not delay_ms:
        return [(p,f,f["at_s"],f["update_sequence"]) for p,f in frames]
    output = []
    for sequence,(batch,at) in enumerate(groups([f for p,f in frames],delay_ms,preserve),1):
        last = batch[-1]["update_sequence"]
        output.append((frames[last-1][0],merge(batch,sequence),at,last))
    return output


def evaluate(path, folder):
    folder.mkdir()
    config_path = path.with_name("config.json")
    config = live.load_json(config_path.read_bytes())
    rows = live.read_observations(path)
    if rows[-1]["kind"]!="session_end":
        raise ValueError("Complete recording required")
    frames = list(live.publication_frames(path,config,True,True,event_driven=True))
    times = {ev["sequence"]:f["at_s"] for _,f in frames for ev in f["events"]}
    results = {}
    for mode,delay,keep in [("immediate",0,False),("fixed",5,True),("burst",5,False),
                            ("burst50",50,False),("burst60",60,False),("burst100",100,False)]:
        batches = schedule(frames,delay,keep)
        archive = folder/(mode+".jsonl")
        pairs = [(p,f) for p,f,_,_ in batches]
        keys = {f["update_sequence"] for _,f,_,old in batches if old%4==0}
        publish = live.publish
        def sender(*args,**kwargs):
            if keep:
                kwargs.update(delta_checkpoint=len(batches)+1,checkpoint_on_work_events=True)
            return publish(*args,**kwargs)
        if keep:
            with patch.object(live,"publication_frames",return_value=iter(pairs)), \
                 patch.object(live,"publish",sender), \
                 patch.object(live,"work_checkpoint",side_effect=lambda f:f["update_sequence"] in keys):
                stats = measure(path,config,archive,True,4,True,True,True)
        else:
            stats = measure(path,config,archive,True,4,True,True,True,burst_ms=delay)
        received = [live.load_json(line) for line in archive.read_bytes().splitlines()]
        if len(received)!=len(batches):
            raise ValueError("Missing batch")
        observed = []
        waits = {}
        trace = []
        for token,(p,f,sent,last) in zip(received,batches):
            if live.encode(token)!=live.encode(live.export_frame(p,f)):
                raise ValueError("Delivery mismatch")
            if live.encode(live.unity_frame(token)["snapshot"])!=live.encode(frames[last-1][1]["snapshot"]):
                raise ValueError("Boundary state changed")
            for ev in token["events"]:
                observed.append(ev)
                wait = (sent-times[ev["sequence"]])*1000
                if wait < -1e-6 or wait > delay+1e-6 or (ev["kind"] in URGENT and wait>1e-6):
                    raise ValueError("Deadline or priority violation")
                waits.setdefault(ev["kind"],[]).append(round(wait,6))
            trace.append(dict(original_end=last,dispatch_s=sent,events=len(token["events"])))
        if live.encode(observed)!=live.encode(rows):
            raise ValueError("Observation sequence mismatch")
        replay = "complete"
        try:
            live.archived_delivery(archive)
        except ValueError as error:
            if not any(e["kind"]=="gap" for e in rows):
                raise
            replay = "withheld: "+str(error)
        if any(e["kind"]=="gap" for e in rows):
            replay = "gap present; "+("archive parsed" if replay=="complete" else replay)
        results[mode]=dict(http=stats["http_total_bytes"],body=stats["sent_body_bytes"],
            updates=len(batches),full=sum(t["kind"]=="full" for t in stats["trace"]),
            observed=len(rows),boundary_equal=True,history=replay,
            max_extra_ms={k:max(v) for k,v in waits.items()},schedule=trace,trace=stats["trace"])
        print(path.parent.name,mode,results[mode]["http"],len(batches),results[mode]["full"],replay,flush=True)
    return dict(input_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                config_sha256=hashlib.sha256(config_path.read_bytes()).hexdigest(),results=results)


if __name__=="__main__":
    folder=ROOT/"SceneTokenLogs"/datetime.now().strftime("burst-%Y%m%d-%H%M%S-%f")
    folder.mkdir()
    print(folder,flush=True)
    for name,path in INPUTS.items():
        data=evaluate(path,folder/name)
        (folder/(name+".json")).write_text(json.dumps(data,indent=2),encoding="utf8")
