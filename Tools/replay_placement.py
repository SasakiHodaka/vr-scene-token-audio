"""Project saved Unity object observations onto the standalone receiver and Unity view."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT/"SceneTokenLogs/offline-research-20261208/unity-seed-11/unity/observations.jsonl"


def frames(rows):
    positions, rotations, attachments = {}, {}, {}
    changed = set()
    first = rows[0]
    keys = ("session_id","clock_id","coordinate_frame")
    stream = {k:first[k] for k in keys}
    for i,r in enumerate(rows,1):
        if r["sequence"] != i or any(r[k] != stream[k] for k in keys) or r["kind"] == "gap":
            raise ValueError("incomplete archive")
        part = r.get("object_id")
        if not part:
            continue
        action = r.get("action")
        if not r["known"]:
            raise ValueError("unknown part observation")
        if r["kind"] == "pose" and r.get("has_position"):
            positions[part] = dict(name=part,xyz=[r["position"][k] for k in "xyz"],id=r["event_id"])
        elif action in ("attach","detach"):
            attachments[part] = [dict(attached=action=="attach",target_id=r["target_id"]),r["event_id"]]
        elif action == "object_orientation":
            rotations[part] = [json.loads(r["evidence_note"]),r["event_id"]]
            changed.add(part)
            if len(changed) == 32:
                if set(positions) != changed or set(rotations) != changed:
                    raise ValueError("unexpected inventory")
                changed.clear()
                yield json.loads(json.dumps(dict(stream,schema="pc-support/1",valid=True,
                    at_s=r["observed_at_s"],sequence=i,version=r["event_id"],
                    scene=dict(points=list(positions.values())),rotation=rotations,attachments=attachments)))
    if changed:
        raise ValueError("incomplete final sample")


def run(source, folder, delay):
    raw = source.read_bytes()
    rows = [json.loads(x) for x in raw.splitlines()]
    packets = list(frames(rows))
    if not packets:
        raise ValueError("no complete sample")
    folder.mkdir(parents=True,exist_ok=False)
    output = folder/"live.json"
    command = [sys.executable,"-X","utf8","-B",str(ROOT/"Tools/pc_receiver.py"),"--unity-out",str(output)]
    seen = {}
    totals = dict(frames=0, positions=0, rotations=0, attachment_flags=0, bytes=0)
    with subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
        try:
            for n,t in enumerate(packets,1):
                message = dict(schema="pc-delivery/1",number=n,snapshot=t)
                data = json.dumps(message,separators=(",",":")).encode()+b"\n"
                child.stdin.write(data)
                child.stdin.flush()
                reply = child.stdout.readline()
                received = json.loads(reply)
                if received.get("sequence") != t["sequence"]:
                    raise ValueError(received)
                frame = json.loads(output.read_bytes())
                if n == 1 or n == len(packets):
                    (folder/("first.json" if n==1 else "last.json")).write_bytes(output.read_bytes())
                points = {p["name"]:p["xyz"] for p in t["scene"]["points"]}
                if len(frame["parts"])!=32 or {p["id"] for p in frame["parts"]}!=set(points):
                    raise ValueError("part ID mismatch")
                for p in frame["parts"]:
                    key = p["id"]
                    xyz = [p[k] for k in "xyz"]
                    target = t["attachments"].get(key,[{}])[0]
                    if (xyz!=points[key] or p["rotation"]!=t["rotation"][key][0] or
                        p["attached"]!=target.get("attached",False) or
                        p["target"]!=(target["target_id"] if target.get("attached") else "")):
                        raise ValueError("state mismatch")
                    seen.setdefault(key,set()).add(tuple(xyz)+tuple(p["rotation"][k] for k in "xyzw"))
                totals["frames"] += 1
                totals["bytes"] += len(data)+len(reply)
                for key in ("positions","rotations","attachment_flags"):
                    totals[key] += len(points)
                if delay:
                    time.sleep(delay)
        finally:
            child.stdin.close()
            child.wait(timeout=10)
    totals.update(source_sha256=sha256(raw).hexdigest(),changed=sum(len(v)>1 for v in seen.values()),
                  attached=sum(p["attached"] for p in frame["parts"]))
    (folder/"report.json").write_text(json.dumps(totals,indent=2),encoding="utf8")
    print(totals)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    parser.add_argument("--source",type=Path,default=DEFAULT)
    parser.add_argument("--delay",type=float,default=0)
    args = parser.parse_args()
    run(args.source,args.folder,args.delay)
