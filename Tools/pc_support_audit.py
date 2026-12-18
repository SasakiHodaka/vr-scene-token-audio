"""Offline checks on PC workbench evidence. Does not train or update models."""
import json
from collections import Counter
from pathlib import Path
from statistics import median
import sys
from scene_token_projection_increment import fingerprint
from unity_observation_pipeline import read_observations


def audit(folder):
    rows=read_observations(folder/"observations.jsonl")
    logs=[json.loads(line) for line in (folder/"events.jsonl").read_bytes().splitlines()]
    tokens=[e["token"] for e in logs if e["kind"]=="received"]
    counts=Counter()
    body=Counter()
    times={}
    decisions={}
    examples=[]
    for t in tokens:
        prefix=rows[:t["sequence"]]
        if fingerprint(prefix)!=t["version"]:
            raise ValueError("Source mismatch")
        poses={}
        rotations={}
        attached={}
        for r in prefix:
            part=r.get("object_id")
            if r["kind"]=="pose" and r.get("has_position"):
                poses[part]=[r["position"][k] for k in "xyz"]
            if r.get("action")=="object_orientation":
                rotations[part]=json.loads(r["evidence_note"])
            if r.get("action")=="attach":
                attached[part]=r["target_id"]
            if r.get("action")=="detach":
                attached.pop(part,None)
        restored={p["name"]:p["xyz"] for p in t["scene"]["points"]}
        if restored!=poses or rotations!={k:v[0] for k,v in t["rotation"].items()}:
            raise ValueError("Pose mismatch")
        if attached!={k:v[0]["target_id"] for k,v in t["attachments"].items() if v[0]["attached"]}:
            raise ValueError("Attachment mismatch")
        counts.update(positions=len(poses),rotations=len(rotations),attachment_sets=1)
    for event in logs:
        kind=event["kind"]
        if "body_bytes" in event:
            body[kind+"/"+event["route"]]+=event["body_bytes"]
        if "elapsed_ms" in event:
            times.setdefault(event.get("route",kind),[]).append(event["elapsed_ms"])
        if kind=="decision" and event["hint"]:
            decisions[event["hint"]["id"]]=event
        if kind=="clear":
            decision=decisions.pop(event["hint"]["id"])
            examples.append(dict(before=decision["version"],hint=decision["hint"],action=decision["action"],
                                 after=event["version"],outcome=event["outcome"],attachments=event["attachments"],
                                 human_label=None))
    elapsed={k:dict(n=len(v),median=round(median(v),3),maximum=round(max(v),3)) for k,v in times.items()}
    return dict(updates=len(tokens),matches=counts,body_bytes=body,elapsed_ms=elapsed,unresolved=len(decisions),
                pairs=examples)


if __name__=="__main__":
    folder=Path(sys.argv[1])
    report=audit(folder)
    (folder/"audit.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(json.dumps({**report,"pairs":len(report["pairs"])}))
