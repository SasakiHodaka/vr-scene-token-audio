"""Run one bounded local development batch and return only decision-relevant facts."""
import argparse
from datetime import timedelta
from pathlib import Path
import subprocess
import sys
import time

import agent_queue as queue
import codex_usage_snapshot as usage
import local_agent_team as team

WINDOWS = (15, 30, 60, 120)


def budget(events, start):
    rows = [row for row in events if row[0] >= start]
    if not rows or rows[0][0] != start:
        return {"status":"missing baseline"}
    _, initial, periods = rows[0]
    window = periods["primary"]
    if window[:2] != ("codex", 300) or not window[2] or initial["primary"] is None:
        return {"status":"missing five-hour window"}
    remaining = 100 - initial["primary"]
    rate = min(25, remaining/2)
    out = dict(start=start.isoformat(), initial_remaining=remaining, points_per_hour=rate,
               ideal_per_hour=min(20,remaining/2), checkpoints={})
    elapsed = (rows[-1][0]-start).total_seconds()/60
    out["observed_minutes"] = round(elapsed,2)
    def delta(i):
        if rows[i][0].timestamp() >= window[2]:
            return None
        return usage.snapshot(rows[:i+1],start)["delta"]["used_percent"]["primary"]
    used = delta(len(rows)-1)
    out["used_points"] = used
    if used is not None:
        out["remaining_per_15min"] = round(max(0,min(5,(remaining-used)*15/(120-elapsed))),2) if elapsed<120 else None
    for minutes in WINDOWS:
        deadline = start+timedelta(minutes=minutes)
        i = next((j for j,r in enumerate(rows) if r[0]>=deadline),None)
        value = delta(i) if i is not None and rows[i][0]-deadline <= timedelta(seconds=60) else None
        limit = minutes*rate/60
        out["checkpoints"][minutes] = dict(target=minutes/60*25,ideal=minutes/60*20,
            adjusted=limit,used=value,within_budget=None if value is None else value<=limit)
    out["status"] = ("unknown" if used is None else
                     "local_only" if used>elapsed*rate/60 else "on_pace")
    return out


def run(batch, plan="lean-review.json"):
    root = queue.HOME/batch
    import re
    if not re.fullmatch(r"[a-z0-9_-]+\.json",plan):
        raise ValueError("Expected plan filename in docs")
    queue.init(root,queue.read(team.ROOT/"docs"/plan))
    start = time.monotonic()
    queue.supervise(root,2,0)
    report = queue.status(root)
    with (root/"checks.log").open("ab") as log:
        checks = subprocess.run([sys.executable,"-B","-m","unittest","discover","-s","Tools/tests",
                                 "-p","test_lean_cycle.py"],cwd=team.ROOT,stdout=log,stderr=log,timeout=60)
    pilot = subprocess.run([sys.executable,"-B","Tools/run_parallel_pilot.py"],cwd=team.ROOT,
                           stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=1500)
    (root/"pilot.log").write_text(pilot.stdout,encoding="utf8")
    summary = dict(changes=[],tests={"budget":checks.returncode,"fixed_pc_pilot":pilot.returncode},
                   unresolved=[],seconds=round(time.monotonic()-start,2))
    if pilot.stdout and not pilot.returncode:
        summary["tests"]["evidence"] = pilot.stdout.splitlines()[0]
    summary["models"]=report["models"]
    summary["tasks"]=[]
    for job in report["jobs"]:
        entry=dict(id=job["id"],mode=job["spec"]["mode"],state=job["state"],tries=job["tries"])
        summary["tasks"].append(entry)
        if job["state"]=="pending_human":
            record=queue.read(root/job["owner"]/"result/status.json")
            entry["review"]=record["reviewer"]["answer"]["reason"][:200]
            if job["spec"].get("test"):
                entry["candidate_test"]=job["spec"]["test"]
        if job["state"] == "pending_human" and job["spec"]["mode"] == "propose":
            summary["changes"].append(str(root/job["owner"]/"result/proposal.diff"))
        if job["state"] != "done":
            summary["unresolved"].append([job["id"],job["state"],job["reason"]])
    team.save(root/"brief.json",summary)
    print(root/"brief.json",flush=True)
    return int(bool(checks.returncode or pilot.returncode or any(j["state"]=="failed" for j in report["jobs"])))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since",type=usage.iso)
    parser.add_argument("--run")
    parser.add_argument("--plan",default="lean-review.json")
    args=parser.parse_args()
    if args.since:
        import json
        print(json.dumps(budget(usage.current_events(),args.since),indent=2))
    if args.run:
        import re
        if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,39}",args.run):
            parser.error("Invalid batch name")
        raise SystemExit(run(args.run,args.plan))
    if not args.since:
        parser.error("Specify --run or --since")
