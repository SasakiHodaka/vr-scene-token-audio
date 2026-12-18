"""Durable local work queue. No model-supplied commands and no changes to the main checkout."""
import argparse
import ast
import hashlib
import json
import re
import sqlite3
import subprocess
import sys
import tempfile
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from uuid import uuid4

import local_agent_team as team

HOME = team.ROOT / "SceneTokenLogs" / "queues"
LEASE = 1200
FIXTURES = {
    "sum": ("add", "-", "+"),
    "product": ("multiply", "+", "*"),
    "difference": ("subtract", "+", "-"),
}


def fixture(key, correct=False):
    fn, wrong, right = FIXTURES[key]
    return f"def {fn}(a, b):\n    return a {right if correct else wrong} b\n"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def git(path, *args):
    return subprocess.check_output(["git", "-c", "core.autocrlf=false", "-c", "core.hooksPath=NUL",
                                    *args], cwd=path, text=True, timeout=60).strip()


def database(root):
    db = sqlite3.connect((root/"queue.db").resolve().as_uri()+"?mode=rw", uri=True,
                         isolation_level=None, timeout=30)
    db.row_factory = sqlite3.Row
    return db


def init(root, tasks):
    if not tasks:
        raise ValueError("Empty batch")
    seen = set()
    prepared = []
    for item in tasks:
        spec = dict(item)
        name = spec["id"]
        if not re.fullmatch("[a-z][a-z0-9_-]{0,31}", name) or name in seen:
            raise ValueError("Invalid or duplicate id")
        deps = spec.setdefault("after", [])
        if not isinstance(deps, list) or not set(deps) <= seen:
            raise ValueError("Dependencies must appear first")
        seen.add(name)
        if set(spec) - {"id","after","mode","file","symbol","goal","fixture","docstring","difficulty","test"}:
            raise ValueError("Unexpected task fields")
        if "test" in spec:
            if (spec.get("mode")!="propose" or spec.get("fixture") or not spec.get("symbol")
                    or not re.fullmatch(r"test_[a-z0-9_]+",spec["test"])):
                raise ValueError("Expected scoped proposal and a unit test module")
            _,spec["test_hash"]=team.source("Tools/tests/"+spec["test"]+".py")
        if spec.get("fixture"):
            key = spec["fixture"]
            source = fixture(key)
            spec.update(file=f"Tools/{key}.py", mode="propose", symbol=FIXTURES[key][0],
                        goal=f"Correct the arithmetic. Use operator {FIXTURES[key][2]} in the return expression only.")
        else:
            if spec.get("mode") not in ("review", "propose") or not spec.get("goal"):
                raise ValueError("Expected review or propose with goal")
            source, spec["source_hash"] = team.source(spec["file"], spec.get("symbol"))
            team.scope(source, spec.get("symbol"))
        if spec.get("docstring") and (not spec.get("symbol") or spec["mode"] != "propose"):
            raise ValueError("Docstrings require a proposal and a symbol")
        if spec.get("difficulty", "standard") not in ("standard", "expert"):
            raise ValueError("Unknown difficulty")
        spec["snapshot"] = hashlib.sha256(source.encode()).hexdigest()
        prepared.append((spec, source))
    root.mkdir(parents=True)
    repo = root/"base"
    repo.mkdir()
    git(repo, "init", "-q")
    for spec, source in prepared:
        path = repo/spec["file"]
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists() and path.read_bytes() != source.encode():
            raise ValueError("Conflicting sources")
        path.write_bytes(source.encode())
    git(repo, "add", "--", "Tools")
    git(repo, "-c", "user.name=LocalQueue", "-c", "user.email=queue@localhost",
        "commit", "-q", "--no-gpg-sign", "-m", "Frozen selected files only")
    base = git(repo, "rev-parse", "HEAD")
    with closing(sqlite3.connect(root/"queue.db")) as db:
        db.executescript("""
        CREATE TABLE jobs(id TEXT PRIMARY KEY, spec TEXT, state TEXT, tries INTEGER DEFAULT 0,
                          owner TEXT, expires REAL, reason TEXT);
        CREATE TABLE attempts(id TEXT, owner TEXT PRIMARY KEY, started REAL, finished REAL,
                              state TEXT, report TEXT);
        CREATE TABLE decisions(id TEXT, time REAL, decision TEXT);
        """)
        for spec, _ in prepared:
            spec["base"] = base
            state = "handoff" if spec.get("difficulty") == "expert" else "queued"
            db.execute("INSERT INTO jobs(id,spec,state) VALUES(?,?,?)",
                       (spec["id"], json.dumps(spec), state))
        db.commit()


def claim(root):
    with closing(database(root)) as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        for row in db.execute("SELECT * FROM jobs WHERE state='running' AND expires<?", (now,)).fetchall():
            db.execute("UPDATE attempts SET state='expired',finished=? WHERE owner=?", (now,row["owner"]))
            db.execute("UPDATE jobs SET state=?,reason='lease expired' WHERE id=?",
                       ("queued" if row["tries"] < 2 else "failed", row["id"]))
        rows = db.execute("SELECT * FROM jobs ORDER BY rowid").fetchall()
        states = {r["id"]: r["state"] for r in rows}
        for row in rows:
            spec = json.loads(row["spec"])
            if row["state"] != "queued" or any(states[d] != "done" for d in spec["after"]):
                continue
            owner = uuid4().hex
            db.execute("UPDATE jobs SET state='running',tries=tries+1,owner=?,expires=?,reason=NULL WHERE id=?",
                       (owner,now+LEASE,row["id"]))
            db.execute("INSERT INTO attempts VALUES(?,?,?,NULL,'running',NULL)", (row["id"],owner,now))
            db.commit()
            if row["tries"] and row["reason"] and not spec.get("fixture"):
                spec["goal"]+="\nPrevious attempt failed. Correct this diagnostic: "+row["reason"][:300]
            return spec, owner, row["tries"]+1
        db.commit()


def finish(root, owner, state, reason, report):
    with closing(database(root)) as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        if not db.execute("UPDATE jobs SET state=?, reason=? WHERE owner=? AND state='running' AND expires>?",
                          (state, reason, owner, now)).rowcount:
            raise RuntimeError("Stale owner cannot finish")
        db.execute("UPDATE attempts SET state=?,finished=?,report=? WHERE owner=?",
                   (state, now, json.dumps(report), owner))
        db.commit()


def validate(spec, folder):
    work = folder/"tree"
    path = work/spec["file"]
    if git(work,"rev-parse","HEAD") != spec["base"] or path.is_symlink():
        raise ValueError("Wrong base or symbolic link")
    original = subprocess.check_output(["git","show","HEAD:"+spec["file"]], cwd=work).decode()
    if hashlib.sha256(original.encode()).hexdigest() != spec["snapshot"]:
        raise ValueError("Snapshot mismatch")
    if not spec.get("fixture") and team.source(spec["file"], spec.get("symbol"))[1] != spec["source_hash"]:
        raise ValueError("Main checkout changed")
    record = read(folder/"result/status.json")
    if record["status"] != "pending_human" or record["reviewer"]["answer"]["verdict"] != "pass":
        raise ValueError("No passing review")
    expected = original
    if spec["mode"] == "propose":
        expected = team.checked_edit(original,record["developer"]["answer"],spec.get("symbol"),spec.get("docstring"))
        if (folder/"result/proposal.diff").read_bytes() != team.proposal(spec["file"],original,expected).encode():
            raise ValueError("Patch mismatch")
    if path.read_bytes() != expected.encode():
        raise ValueError("Output mismatch")
    changed = git(work,"status","--porcelain","--untracked-files=all","--ignored").splitlines()
    if changed != (["M "+spec["file"]] if expected != original else []):
        raise ValueError("Unexpected files or staging")
    compile(expected,spec["file"],"exec")
    if spec.get("fixture") and ast.dump(ast.parse(expected)) != ast.dump(ast.parse(fixture(spec["fixture"],True))):
        raise ValueError("Frozen arithmetic test failed")


def candidate_test(spec, folder):
    # Use only project-controlled tests. The worktree contains just the selected files.
    filename=spec["test"]+".py"
    with tempfile.TemporaryDirectory() as tmp:
        tools=Path(tmp)/"Tools"
        tests=tools/"tests"
        tests.mkdir(parents=True)
        for path in (team.ROOT/"Tools").glob("*.py"):
            if not path.is_symlink():
                shutil.copyfile(path,tools/path.name)
        target=Path(tmp)/spec["file"]
        shutil.copyfile(folder/"tree"/spec["file"],target)
        test=tests/filename
        shutil.copyfile(team.ROOT/"Tools"/"tests"/filename,test)
        if hashlib.sha256(test.read_bytes()).hexdigest()!=spec["test_hash"]:
            raise ValueError("Approved test changed")
        result=subprocess.run([sys.executable,"-I","-B","-m","unittest","discover","-s",str(tests),
                               "-p",filename],cwd=tmp,capture_output=True,timeout=90)
        text=result.stdout+result.stderr
        (folder/"checks.log").write_bytes(text)
        if result.returncode or not re.search(rb"Ran [1-9]\d* tests? in",result.stderr):
            raise ValueError("Candidate test failed: "+text.decode(errors="replace")[-240:])


def perform(root, spec, owner, number):
    folder = root/owner
    folder.mkdir()
    work = folder/"tree"
    result = folder/"result"
    report = {}
    try:
        git(root/"base","worktree","add","--quiet","--detach",str(work.resolve()),spec["base"])
        path = work/spec["file"]
        original = path.read_bytes().decode()
        if hashlib.sha256(original.encode()).hexdigest() != spec["snapshot"]:
            raise ValueError("Bad checkout")
        models = team.doctor()
        team.save(folder/"models.json",models)
        outcome = team.task(result,spec["file"],original,spec["goal"],spec["mode"],
                            symbol=spec.get("symbol"),docstring=spec.get("docstring",False),
                            models=models,fresh=number>1 or bool(spec.get("fixture")))
        row = read(result/"status.json")
        for role in ("developer","reviewer","failed_usage"):
            if role in row:
                report[role] = {k:v for k,v in row[role].items() if k != "answer"}
        if outcome != "pending_human":
            raise ValueError(row.get("error") or row.get("reviewer",{}).get("answer",{}).get("reason") or outcome)
        if spec["mode"] == "propose":
            candidate = team.checked_edit(original,row["developer"]["answer"],spec.get("symbol"),spec.get("docstring"))
            path.write_bytes(candidate.encode())
        validate(spec,folder)
        if spec.get("test"):
            candidate_test(spec,folder)
            validate(spec,folder)
        return ("done" if spec.get("fixture") else "pending_human"), None, report
    except Exception as error:
        return ("queued" if number < 2 else "failed"), str(error)[:300], report


def worker(root):
    while job := claim(root):
        spec, owner, number = job
        finish(root, owner, *perform(root,spec,owner,number))


def supervise(root, workers, seconds):
    deadline = time.monotonic()+seconds
    while True:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(worker,[root]*workers))
        summary = status(root)
        team.save(root/"handoff.json",summary)
        if time.monotonic() >= deadline or all(j["state"] in ("done","failed") for j in summary["jobs"]):
            return
        time.sleep(min(3, max(0, deadline-time.monotonic())))


def decision(root, name, approve):
    with closing(database(root)) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM jobs WHERE id=?",(name,)).fetchone()
        if not row or row["state"] != ("pending_human" if approve else "handoff"):
            raise ValueError("Invalid transition")
        if approve:
            validate(json.loads(row["spec"]),root/row["owner"])
        state = "done" if approve else "queued"
        db.execute("UPDATE jobs SET state=? WHERE id=?",(state,name))
        db.execute("INSERT INTO decisions VALUES(?,?,?)",(name,time.time(),state))
        db.commit()


def status(root):
    with closing(database(root)) as db:
        rows = [dict(r) for r in db.execute("SELECT * FROM jobs")]
        attempts = [dict(r) for r in db.execute("SELECT * FROM attempts")]
        decisions = [dict(r) for r in db.execute("SELECT * FROM decisions")]
    states = {r["id"]:r["state"] for r in rows}
    for row in rows:
        row["spec"] = json.loads(row["spec"])
        row["waiting_for"] = [d for d in row["spec"]["after"] if states[d]!="done"]
    metrics = {}
    for attempt in attempts:
        attempt["report"] = json.loads(attempt["report"] or "{}")
        for role,r in attempt["report"].items():
            model = r.get("model","unknown")
            stats = metrics.setdefault(model,dict(calls=0,cache_hits=0,seconds=0,input_tokens=0,output_tokens=0,
                                                  validated_tasks=0,participations=0,api_fee=0))
            stats["participations"] += 1
            stats["validated_tasks"] += int(attempt["state"] in ("done","pending_human"))
            stats["cache_hits" if r.get("cached") else "calls"] += 1
            for key in ("seconds","input_tokens","output_tokens"):
                stats[key] += r.get(key) or 0
            stats["task_pass_rate"] = stats["validated_tasks"]/stats["participations"]
    return dict(jobs=rows,attempts=attempts,models=metrics,decisions=decisions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["init","demo","run","status","approve","release"])
    parser.add_argument("batch")
    parser.add_argument("arg",nargs="?")
    parser.add_argument("--jobs",type=int,choices=[1,2],default=1)
    parser.add_argument("--watch",type=int,default=0,help="Seconds to wait for approvals or expired leases")
    args = parser.parse_args()
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,39}",args.batch):
        parser.error("Invalid batch")
    root = HOME/args.batch
    if args.action == "demo":
        init(root,[dict(id="sum",fixture="sum"),dict(id="product",fixture="product"),
                   dict(id="difference",fixture="difference",after=["sum","product"])])
    elif args.action == "init":
        init(root,read(Path(args.arg)))
    elif args.action == "run":
        supervise(root,args.jobs,args.watch)
    elif args.action in ("approve","release"):
        decision(root,args.arg,args.action=="approve")
    report = status(root)
    team.save(root/"handoff.json",report)
    print(json.dumps({j["id"]:j["state"] for j in report["jobs"]}),root)
    return int(any(j["state"]=="failed" for j in report["jobs"]))


if __name__ == "__main__":
    raise SystemExit(main())
