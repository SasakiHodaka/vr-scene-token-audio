"""E1/E4/E5 development pilot. Separate scripted inputs from answer-only scoring."""
from pathlib import Path
from datetime import datetime
import argparse
import json
import math
from collections import Counter

import expert_replay_3d as replay
from pc_rework_trial import Trial
from unity_observation_pipeline import encode, produce, read_observations, observation_status
from scene_token_collaboration import export_frame
from forecast_pilot import evaluate

ROOT=Path(__file__).resolve().parents[1]
GROUPS=("attachment","process","position","rotation","speech","relation","history")
PROFILES={"state":GROUPS[:-1],"history":GROUPS,"summary":GROUPS,"summary_count":GROUPS,
          **{"without_"+k:tuple(x for x in GROUPS if x!=k) for k in GROUPS[:-1]}}


def project(rows,packet,profile):
    selected=PROFILES[profile]
    snap=packet["tokens"][-1]["snapshot"]
    data={"schema":"composition-pilot/1","frame":packet["metadata"]["coordinate_frame"]}
    for k in selected:
        data[k]={}
    for address,cell in snap["state_end"].items():
        domain,obj,field=json.loads(address)
        group=field if domain=="object" else ("speech" if field=="transcript" else domain)
        if group not in selected or observation_status(cell)!="known":
            continue
        data[group][obj]=[cell["value"],cell["evidence_id"],cell["observed_at_s"]]
    if "relation" in selected:
        data["relation"]={r["source"]:[r["target"],r["evidence_id"],r["observed_at_s"]]
                          for r in snap["relations"].values() if r["kind"]=="uses_part" and not r["retracted"]}
    if "history" in selected:
        if any(r["kind"]=="gap" or (r.get("known") is not True and (r["kind"]=="operation" or r.get("action")=="attachment_rejected")) for r in rows):
            del data["history"]
        else:
            events=[[r["action"],r.get("object_id"),r["observed_at_s"],r["event_id"]]
                    for r in rows if r["kind"]=="operation" or r.get("action")=="attachment_rejected"]
            data["history"]=summarize(events) if profile in ("summary","summary_count") else events
            if profile=="summary_count":
                data["history"]["grab_count"]=sum(e[0]=="grab" for e in events)
    return data


def summarize(events):
    work=[e for e in events if e[0]!="attachment_rejected"]
    return dict(detach=[e[3] for e in events if e[0]=="detach"],
                rejected=[e[3] for e in events if e[0]=="attachment_rejected"],
                pauses=[[a[3],b[3]] for a,b in zip(work,work[1:]) if b[2]-a[2]>=10])


def decode(data):
    out={}
    for name,part in (("leg_xyz","magnetic-leg"),("board_xyz","upper-board")):
        if part in data.get("position",{}):
            p=data["position"][part][0]
            out[name]=[p[k] for k in "xyz"]
    if "upper-board" in data.get("rotation",{}):
        q=data["rotation"]["upper-board"][0]
        out["yaw"]=round(math.degrees(2*math.atan2(q["y"],q["w"])),4)
    if "upper-board" in data.get("attachment",{}):
        v=data["attachment"]["upper-board"][0]
        if v["attached"]:
            out.update(mount=v["target_id"])
        matches=[obj for obj,cell in data["attachment"].items() if cell[0]["attached"] and cell[0]["target_id"]=="board-slot"]
        if len(matches)==1:
            out["part"]=matches[0]
    if "upper-board" in data.get("process",{}):
        out["phase"]=data["process"]["upper-board"][0]
    if data.get("speech"):
        out["question"]=max(data["speech"].values(),key=lambda x:x[2])[0]["text"]
    if "landing-leg" in data.get("relation",{}):
        out["relation"]=data["relation"]["landing-leg"][0]
    if "history" in data:
        h=data["history"]
        if isinstance(h,list):
            out["grabs"]=sum(e[0]=="grab" for e in h)
            h=summarize(h)
        if "grab_count" in h:
            out["grabs"]=h["grab_count"]
        out.update(detached=bool(h["detach"]),rejected=bool(h["rejected"]),pause=bool(h["pauses"]))
    return out


def ask_local(data):
    import local_agent_team as team
    model=team.REVIEWER
    return team.ask(model,
        "Was any attachment attempt rejected? Use only history. Missing history means unknown. "
        "A complete history with no attachment_rejected event or empty rejected list means no. "
        "Return yes, no or unknown.",
        data,{"answer":{"type":"string","enum":["yes","no","unknown"]}},team.doctor())


def run_study(folder,ai=False):
    folder.mkdir(parents=True)
    protocol=json.loads((ROOT/"docs/pc-rework-protocol.json").read_text(encoding="utf-8-sig"))
    trials={}
    for case,branch in protocol["branches"].items():
        trial=Trial("workbench-"+case)
        for cmd in protocol["start"]+branch+protocol["finish"]:
            trial.command(cmd)
        path=trial.save(folder/case)
        rows=read_observations(path)
        packet=produce(rows,{})
        archive=path.with_name("archive.jsonl")
        archive.write_bytes(b"".join(encode(export_frame(packet,f))+b"\n" for f in packet["tokens"]))
        path.with_name("expert.html").write_text(replay.render(replay.prepare(archive)),encoding="utf8")
        path.with_name("forecast.json").write_bytes(encode(evaluate(rows)))
        trials[case]={}
        for profile in PROFILES:
            data=project(rows,packet,profile)
            raw=encode(data)
            path.with_name(profile+".json").write_bytes(raw)
            trials[case][profile]=dict(size=len(raw),answers=decode(json.loads(raw)))
            if ai and profile in ("state","history","summary"):
                trials[case][profile]["ai"]=ask_local(json.loads(raw.replace(("workbench-"+case+"/").encode(),b"trial/")))
                if profile=="summary":
                    focus={"history":{"rejected":data["history"]["rejected"]}} if "history" in data else {}
                    trials[case][profile]["focused"]=ask_local(json.loads(encode(focus).replace(("workbench-"+case+"/").encode(),b"trial/")))
    # No model calls or projection changes after scoring labels are read.
    labels=json.loads((ROOT/"docs/pc-rework-answers.json").read_text(encoding="utf-8-sig"))
    counts={p:Counter() for p in PROFILES}
    for case,profiles in trials.items():
        truth={**labels["shared"],**labels["cases"][case]}
        for profile,item in profiles.items():
            counter=counts[profile]
            counter["bytes"]+=item["size"]
            for key,value in truth.items():
                answer=item["answers"].get(key)
                counter["missing" if answer is None else "correct" if answer==value else "wrong"]+=1
            count=item["answers"].get("grabs")
            counter["extra_missing" if count is None else "extra_correct" if count==labels["extra_grabs"][case] else "extra_wrong"]+=1
            if "ai" in item:
                pred=item["ai"]["answer"]["answer"]
                expected="unknown" if profile=="state" else "yes" if truth["rejected"] else "no"
                counter["ai_match" if pred==expected else "ai_miss"]+=1
                if "focused" in item:
                    answer=item["focused"]["answer"]["answer"]
                    counter["focus_match" if answer==expected else "focus_miss"]+=1
    (folder/"results.json").write_text(json.dumps(dict(counts=counts,trials=trials),indent=2),encoding="utf8")
    print(json.dumps(counts))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-ai",action="store_true")
    args=parser.parse_args()
    dest=ROOT/"SceneTokenLogs"/datetime.now().strftime("composition-%Y%m%d-%H%M%S-%f")
    print(dest,flush=True)
    run_study(dest,args.local_ai)
