"""Development-only mixed HTTP traffic. No microphone, speech recognition or model evaluation."""
import base64
from collections import Counter
import json
from pathlib import Path
import statistics
import tempfile
import time
from benchmark_integrated_update_frequency import rss_bytes
import pc_support_loop as loop


def run(count=1200):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)/"session"
        app = loop.Session(folder, infer=lambda fact: "check_socket")
        times, memory, traffic = [], [], Counter()
        state = {"expert_view_version":None, "display_only":True}
        pcm = base64.b64encode(bytes(6400)).decode()
        try:
            app.start()
            app.trial.command("grab magnetic-leg")
            app.send(app.trial.observations)
            for i in range(count):
                if i % 200 == 0:
                    memory.append(rss_bytes())
                    app.trial.command("mount board-slot")
                    app.send(app.trial.observations)
                    deadline = time.monotonic()+3
                    while not app.candidate and time.monotonic()<deadline:
                        time.sleep(.005)
                    assert app.candidate and "leg-socket" in app.candidate["text"]
                    app.request("decision",dict(action="approve",version=app.version))
                    app.request("fetch",dict(part="magnetic-leg",version=app.version))
                app.trial.command("move 0.5 0.5 0.5")
                start = time.perf_counter()
                app.send(app.trial.observations,compact_ack=True)
                times.append((time.perf_counter()-start)*1000)
                if i == count//2:
                    state["expert_view_version"]="lost-base"
                r = app.request("state", state)
                if i == count//2:
                    assert r["expert_view_resync"]
                view = r.get("integrated_expert_view") or r["integrated_expert_delta"]
                state.update(version=app.version, since=app.token["sequence"],
                             expert_view_version=view["version"],forecast_id=r.get("forecast_id",state.get("forecast_id")))
                for role, other in (("learner","coach"), ("coach","learner")):
                    app.request("voice",dict(role=role,version=app.version,stream_id=role,
                                             pcm=pcm,sequence=i+1,asr=False))
                    packet=app.request("listen",dict(role=other,timeout_s=0))
                    assert packet["sequence"]==i+1 and packet["pcm"]==pcm
            memory.append(rss_bytes())
            version=app.version
            assert loop.capture(app.rows)["version"] == version
            remaining = {role:len(q) for role,q in app.voice.queues.items()}
        finally:
            app.stop()
        resumed=loop.Session(folder,infer=None,resume=True)
        try:
            resumed.start()
            assert resumed.version==version and resumed.resume_checkpoint_status=="checkpoint_restored"
            cases=len(resumed.support_history)
        finally:
            resumed.stop()
        with (folder/"events.jsonl").open(encoding="utf8") as log:
            for line in log:
                row=json.loads(line)
                if row["kind"]=="http":
                    traffic[row["route"]]+=row["body_bytes"]
        return dict(updates=count, first100_ms=statistics.median(times[:100]),
                    last100_ms=statistics.median(times[-100:]), max_ms=max(times),
                    mean_ms=statistics.mean(times),p95_ms=sorted(times)[int(count*.95)-1],
                    parent_working_set_bytes=memory, remaining=remaining,
                    http_body_bytes=traffic,total_bytes=sum(traffic.values()),
                    checkpoint=resumed.resume_checkpoint_status, cases=cases)


if __name__=="__main__":
    result=json.dumps(run(),indent=2)
    Path("SceneTokenLogs").mkdir(exist_ok=True)
    Path("SceneTokenLogs/pc-continuity-dev.json").write_text(result,encoding="utf8")
    print(result)
