"""Quota-gated Codex app-server runner. Requires existing ChatGPT login."""
from __future__ import annotations
import argparse, json, os, queue, subprocess, threading, time, tempfile, hashlib, sys
from pathlib import Path
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[1]
CODEX_CMD=Path(os.environ.get("CODEX_CMD", str(Path(os.environ.get("APPDATA", ""))/"npm"/"codex.cmd")))
CODEX_HOME=Path(os.environ.get("CODEX_HOME", str(Path(os.environ.get("USERPROFILE",str(Path.home())))/".codex")))
MODELS=("gpt-6.3-astra","gpt-6-luna")
THRESHOLDS=(85,35,10)
STATE_PATH=ROOT/"SceneTokenLogs"/"research-runner-state.json"
TASK_PATH=ROOT/"Tools"/"research_tasks.json"


class AppServer:
    def __init__(self, home=None):
        env=os.environ.copy()
        env["CODEX_HOME"]=str(home or CODEX_HOME)
        self.process=subprocess.Popen(["cmd.exe","/d","/c",str(CODEX_CMD),"app-server","--stdio"],
            cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            text=True,encoding="utf-8",errors="replace",bufsize=1)
        self.inbox=queue.Queue()
        self.stderr=[]
        threading.Thread(target=self._read_stdout,daemon=True).start()
        threading.Thread(target=self._read_stderr,daemon=True).start()
        self.counter=0
        result=self.rpc("initialize",{"clientInfo":{"name":"scene-token-research-runner","version":"0.1.0"},"capabilities":{}})
        self.server_info=result
        self.notify("initialized",{})
    def _read_stdout(self):
        for line in self.process.stdout:
            try:self.inbox.put(json.loads(line))
            except Exception as exc:self.inbox.put({"_parse_error":str(exc),"raw":line[:300]})
    def _read_stderr(self):
        for line in self.process.stderr:self.stderr.append(line.rstrip()[-1000:])
    def notify(self,method,params):
        self.process.stdin.write(json.dumps({"jsonrpc":"2.0","method":method,"params":params})+"\n")
        self.process.stdin.flush()
    def rpc(self,method,params=None,timeout=25):
        self.counter+=1; request_id=self.counter
        payload={"jsonrpc":"2.0","id":request_id,"method":method}
        if params is not None:payload["params"]=params
        self.process.stdin.write(json.dumps(payload,ensure_ascii=False)+"\n");self.process.stdin.flush()
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            try:message=self.inbox.get(timeout=min(.5,max(.01,deadline-time.monotonic())))
            except queue.Empty:continue
            if message.get("id")==request_id:
                if "error" in message:raise RuntimeError(f"{method}: {message['error']}")
                return message["result"]
            self.on_notification(message)
        raise TimeoutError(f"app-server timeout for {method}")
    def on_notification(self,message):
        method=message.get("method")
        if method=="account/rateLimits/updated":
            self.last_update=message.get("params")
    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            try:self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:self.process.kill()
    def __enter__(self):return self
    def __exit__(self,*_):self.close()


def remaining(snapshot):
    limits=snapshot.get("rateLimits",snapshot)
    primary=limits.get("primary") or {}
    secondary=limits.get("secondary") or {}
    if type(primary.get("usedPercent")) not in (float,int) or type(secondary.get("usedPercent")) not in (float,int):
        raise ValueError("Codex did not return both rate-limit windows")
    return dict(primary_remaining=100-primary["usedPercent"],weekly_remaining=100-secondary["usedPercent"],
                primary_reset=primary.get("resetsAt"),weekly_reset=secondary.get("resetsAt"),
                plan=limits.get("planType"), ordinary_allowed=snapshot.get("ordinaryUsageAllowed"))


def select_stage(remaining_pct,current_stage=0):
    if remaining_pct<=10:return None
    target=0 if remaining_pct>85 else 1 if remaining_pct>35 else 2
    return max(current_stage,target)


def stage_for(primary_remaining,weekly_remaining,current=0):
    if weekly_remaining<=0 or primary_remaining<=10:return None
    target=0 if primary_remaining>85 else 1 if primary_remaining>35 else 2
    return max(current,target)


def atomic_json(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".runner-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(data,f,ensure_ascii=False,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def run_local_task(task,timeout=180):
    """Run one fixed repository Python study; never interpret manifest text as shell."""
    if task.get("kind")!="python":raise ValueError("not a local Python task")
    relative=Path(task.get("script",""))
    script=(ROOT/relative).resolve()
    tools_dir=(ROOT/"Tools").resolve()
    if (not relative.parts or relative.is_absolute() or script.parent!=tools_dir or
            not script.name.startswith("research_task_") or script.suffix.lower()!=".py"):
        raise ValueError("local task script must be a research_task_*.py file directly under Tools")
    completed=subprocess.run([sys.executable,"-X","utf8","-B",str(script)],cwd=ROOT,
        capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=timeout,
        shell=False,check=False)
    result={"task":task["id"],"script":relative.as_posix(),"returncode":completed.returncode,
            "stdout":completed.stdout.strip(),"stderr":completed.stderr.strip(),
            "execution":"local-python"}
    if completed.returncode:
        raise RuntimeError(json.dumps(result,ensure_ascii=False))
    return result


def valid_task_manifest(tasks):
    if not isinstance(tasks,list):return False
    ids=set()
    for task in tasks:
        if not isinstance(task,dict) or not isinstance(task.get("id"),str) or task["id"] in ids:return False
        ids.add(task["id"])
        if task.get("kind")=="python":
            if not isinstance(task.get("script"),str):return False
        elif not (isinstance(task.get("prompt"),str) and isinstance(task.get("context"),list)):
            return False
    return True


def load_state(path):
    if not Path(path).exists():return None
    state=json.loads(Path(path).read_text(encoding="utf-8"))
    required=("stage","completed","unresolved","thread_id","period_reset","started_at")
    if any(k not in state for k in required):raise ValueError("runner state is incomplete")
    return state


def rollover(state,limits):
    reset=limits.get("primary_reset")
    if state["period_reset"] is None or reset is None:return state
    if reset!=state["period_reset"]:
        state.update(period_reset=reset,reset_detected=True,
                     previous_reset=state["period_reset"])
    return state


def recover_interrupted(state):
    task=state.pop("current_task",None)
    if task:
        state["unresolved"].append({"task":task,"error":"interrupted before a confirmed turn/completed event"})
    return state


def task_prompt(task):
    docs="\n".join((ROOT/p).read_text(encoding="utf-8") for p in task.get("context",[]))
    return (task["prompt"]+"\n\n保存済み引き継ぎ情報（必要箇所）\n"+docs+
            "\n\n進捗と未解決事項を変更した場合は対応する引き継ぎファイルを更新してください。"
            "変更は小さくし、無関係な差分を触らないでください。")


def read_status(server):
    models=server.rpc("model/list",{"includeHidden":False}).get("data",[])
    ids={m["id"] for m in models}
    missing=set(MODELS)-ids
    if missing:raise RuntimeError(f"Configured model unavailable: {sorted(missing)}")
    limits=remaining(server.rpc("account/rateLimits/read",{}))
    return models,limits


def simulate():
    states=[((100,100,0),0),((85,100,0),1),((84.99,100,0),1),
            ((35,100,1),2),((34.99,100,1),2),((10,100,2),None),
            ((9.99,100,2),None),((60,0,1),None)]
    for values,expected in states:
        actual=stage_for(*values)
        if actual!=expected:raise AssertionError((values,actual,expected))
    return True


def run_turn(server,thread_id,model,prompt,timeout=90):
    result=server.rpc("turn/start",{"threadId":thread_id,"input":[{"type":"text","text":prompt}],
                                    "model":model,"effort":"low"})
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:message=server.inbox.get(timeout=min(1,max(.01,deadline-time.monotonic())))
        except queue.Empty:continue
        if message.get("method")=="turn/completed" and message.get("params",{}).get("threadId")==thread_id:
            turn=message["params"]["turn"]
            if turn.get("status")!="completed":raise RuntimeError(f"turn status {turn.get('status')}")
            turn["_runner_event"]=message
            return turn
        server.on_notification(message)
    raise TimeoutError("turn did not complete")


def turn_text(turn):
    parts=[]
    for item in turn.get("items",[]):
        if item.get("type")=="agentMessage":
            parts.append(item.get("text",""))
    event=turn.get("_runner_event",{})
    for item in event.get("params",{}).get("turn",{}).get("items",[]):
        if item.get("type")=="agentMessage" and item.get("text") and item.get("text") not in parts:
            parts.append(item["text"])
    return "\n".join(parts).strip()


def smoke_switch(server):
    models,_=read_status(server)
    available={m["id"] for m in models}
    if set(MODELS)-available:raise RuntimeError("Astra or Luna is unavailable")
    thread=server.rpc("thread/start",{"model":MODELS[0],"cwd":str(ROOT),
                                     "approvalPolicy":"on-request","sandbox":"read-only"})
    thread_id=thread["thread"]["id"]
    turns=[]
    for model,prompt in ((MODELS[0],"Reply exactly OK."),
                         (MODELS[1],"Reply exactly LUNA. The prior reply was OK."),
                         (MODELS[0],"Reply exactly ASTRA. The prior reply was LUNA.")):
        turn=run_turn(server,thread_id,model,prompt)
        turns.append({"requested_model":model,"turn_id":turn.get("id"),
                      "model":turn.get("model"),"status":turn.get("status")})
    resumed=server.rpc("thread/resume",{"threadId":thread_id,"model":MODELS[0]})
    history=server.rpc("thread/read",{"threadId":thread_id,"includeTurns":True})
    persisted=history.get("thread",{}).get("turns",[])
    turns[-1]["persisted_turn_count"]=len(persisted)
    turns[-1]["persisted_models"]=[t.get("model") for t in persisted if t.get("id") in {x["turn_id"] for x in turns}]
    return {"thread_id":thread_id,"turns":turns,"resume_thread_id":resumed["thread"]["id"]}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--simulate",action="store_true")
    parser.add_argument("--dry-run",action="store_true")
    parser.add_argument("--check",action="store_true",help="read model list and both quota windows only")
    parser.add_argument("--smoke-switch",action="store_true",help="run three tiny, read-only turns Astra/Luna/Astra")
    parser.add_argument("--home",type=Path,default=CODEX_HOME)
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--once",action="store_true",help="run at most one queued research task")
    parser.add_argument("--local-task",help="run exactly one allowlisted local Python research task without a model call")
    parser.add_argument("--state",type=Path,default=STATE_PATH)
    parser.add_argument("--tasks",type=Path,default=TASK_PATH)
    args=parser.parse_args()
    if args.simulate:
        print("threshold/restart/rollover simulation passed");return 0
    if args.dry_run:
        if not simulate():return 2
        tasks=json.loads(args.tasks.read_text(encoding="utf-8"))
        if not valid_task_manifest(tasks):return 2
        print(json.dumps({"mode":"dry-run","task_ids":[x["id"] for x in tasks],
                          "transitions":[{"remaining":v[0],"weekly":v[1],"stage":stage_for(v[0],v[1])}
                                         for v in ((100,100),(85,100),(35,100),(10,100),(60,0))]},
                         ensure_ascii=False));return 0
    if args.local_task:
        tasks=json.loads(args.tasks.read_text(encoding="utf-8"))
        if not valid_task_manifest(tasks):raise ValueError("invalid tasks manifest")
        selected=[t for t in tasks if t["id"]==args.local_task]
        if len(selected)!=1 or selected[0].get("kind")!="python":
            raise ValueError("--local-task must name exactly one local Python task")
        result=run_local_task(selected[0])
        report_dir=ROOT/"SceneTokenLogs"/("local-task-"+datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
        report_dir.mkdir(parents=True,exist_ok=False)
        atomic_json(report_dir/"task-result.json",result)
        atomic_json(report_dir/"final-report.json",{"completed":[args.local_task],
            "execution":"local-python","quota_used":False,"result":result,
            "ended_at":datetime.now(timezone.utc).isoformat()})
        print(json.dumps(result,ensure_ascii=False));return 0
    try:
        with AppServer(args.home) as server:
            models,limits=read_status(server)
            print(json.dumps({"server":server.server_info,"models":[m["id"] for m in models if m["id"] in MODELS],
                              "quota":limits},ensure_ascii=False))
            if args.smoke_switch:
                print(json.dumps(smoke_switch(server),ensure_ascii=False));return 0
            if args.check:return 0
            tasks=json.loads(args.tasks.read_text(encoding="utf-8"))
            if not valid_task_manifest(tasks):raise ValueError("invalid tasks manifest")
            state=load_state(args.state) if args.resume else None
            if args.resume and state is None:raise ValueError("--resume requested but no saved state exists")
            if state is None:
                state=dict(stage=0,completed=[],unresolved=[],thread_id=None,period_reset=limits["primary_reset"],
                           started_at=datetime.now(timezone.utc).isoformat(),started_quota=limits,
                           model_history=[],task_index=0)
            else:
                state=recover_interrupted(state)
            state=rollover(state,limits)
            deadline=time.monotonic()+5*60*60
            report_dir=ROOT/"SceneTokenLogs"/("runner-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
            report_dir.mkdir(parents=True,exist_ok=False)
            tasks_run=0
            while time.monotonic()<deadline:
                _,limits=read_status(server)
                state=rollover(state,limits)
                stage=stage_for(limits["primary_remaining"],limits["weekly_remaining"],state["stage"])
                if stage is None:
                    state["stop_reason"]="primary or weekly quota boundary"
                    break
                state["stage"]=stage
                pending=[t for t in tasks if t["id"] not in state["completed"]]
                if not pending:
                    state["stop_reason"]="all queued tasks completed"
                    break
                task=pending[0];state["current_task"]=task["id"]
                atomic_json(args.state,state)
                if task.get("kind")=="python":
                    try:
                        result=run_local_task(task)
                        state["completed"].append(task["id"]);state.pop("current_task",None)
                        state.setdefault("local_task_history",[]).append(result)
                        tasks_run+=1
                    except Exception as exc:
                        state["unresolved"].append({"task":task["id"],"error":f"{type(exc).__name__}: {exc}"})
                        state.pop("current_task",None);state["task_index"]+=1
                    atomic_json(args.state,state)
                    if args.once:
                        state["stop_reason"]="single-task run requested"
                        break
                    continue
                model=MODELS[0] if stage in (0,2) else MODELS[1]
                if state["thread_id"]:
                    server.rpc("thread/resume",{"threadId":state["thread_id"],"model":model})
                else:
                    thread=server.rpc("thread/start",{"model":model,"cwd":str(ROOT),
                        "approvalPolicy":"on-request","sandbox":"read-only"})
                    state["thread_id"]=thread["thread"]["id"]
                try:
                    turn=run_turn(server,state["thread_id"],model,task_prompt(task),timeout=600)
                    state["completed"].append(task["id"]);state.pop("current_task",None)
                    answer=turn_text(turn)
                    state["model_history"].append({"task":task["id"],"requested_model":model,
                        "turn_id":turn.get("id"),"reported_model":turn.get("model"),
                        "model_verification":"unavailable" if not turn.get("model") else "reported",
                        "answer":answer})
                    tasks_run+=1
                except Exception as exc:
                    state["unresolved"].append({"task":task["id"],"error":f"{type(exc).__name__}: {exc}"})
                    state.pop("current_task",None);state["task_index"]+=1
                _,after=read_status(server);state["last_quota"]=after
                atomic_json(args.state,state)
                if args.once:
                    state["stop_reason"]="single-task run requested"
                    break
            else:state["stop_reason"]="maximum runtime reached"
            state["ended_at"]=datetime.now(timezone.utc).isoformat()
            atomic_json(args.state,state)
            report={"started_at":state["started_at"],"ended_at":state["ended_at"],
                    "started_quota":state.get("started_quota"),"ended_quota":state.get("last_quota",limits),
                    "completed":state["completed"],"unresolved":state["unresolved"],
                    "model_history":state["model_history"],"stop_reason":state.get("stop_reason"),
                    "local_task_history":state.get("local_task_history",[]),
                    "thread_id":state["thread_id"]}
            atomic_json(report_dir/"final-report.json",report)
            for item in state["model_history"]:
                safe="".join(c if c.isalnum() or c in "-_" else "_" for c in item["task"])
                (report_dir/(safe+".md")).write_text(item.get("answer") or
                    "Turn completed. The app-server did not include an assistant message body in the completion payload.\n",
                    encoding="utf-8")
            print(json.dumps(report,ensure_ascii=False));return 0
    except Exception as exc:
        print(f"runner stopped safely: {type(exc).__name__}: {exc}")
        return 2


if __name__=="__main__":raise SystemExit(main())
