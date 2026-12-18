"""Exercise scheduled update rates through the integrated localhost PC loop."""
import json
import statistics
import tempfile
import time
from pathlib import Path
import sys
import argparse

TOOLS=Path(__file__).resolve().parent
ROOT=TOOLS.parent
sys.path.insert(0,str(TOOLS))
import pc_support_loop as loop


def rss_bytes():
    if sys.platform != "win32":
        return None
    import ctypes
    class Counters(ctypes.Structure):
        _fields_=[("cb",ctypes.c_ulong),("PageFaultCount",ctypes.c_ulong),
                  ("PeakWorkingSetSize",ctypes.c_size_t),("WorkingSetSize",ctypes.c_size_t),
                  ("QuotaPeakPagedPoolUsage",ctypes.c_size_t),("QuotaPagedPoolUsage",ctypes.c_size_t),
                  ("QuotaPeakNonPagedPoolUsage",ctypes.c_size_t),("QuotaNonPagedPoolUsage",ctypes.c_size_t),
                  ("PagefileUsage",ctypes.c_size_t),("PeakPagefileUsage",ctypes.c_size_t),
                  ("PrivateUsage",ctypes.c_size_t)]
    counters=Counters();counters.cb=ctypes.sizeof(counters)
    kernel32=ctypes.windll.kernel32
    psapi=ctypes.windll.psapi
    kernel32.GetCurrentProcess.restype=ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes=[ctypes.c_void_p,ctypes.POINTER(Counters),ctypes.c_ulong]
    psapi.GetProcessMemoryInfo.restype=ctypes.c_int
    process=kernel32.GetCurrentProcess()
    if not psapi.GetProcessMemoryInfo(process,ctypes.byref(counters),counters.cb):
        return None
    return counters.WorkingSetSize


def run(updates_per_rate=8):
    results=[]
    for rate in (1,5,10,20):
        with tempfile.TemporaryDirectory(prefix="scene-token-scheduled-rate-") as folder:
            app=loop.Session(Path(folder)/"session",infer=None)
            try:
                app.start()
                app.send(app.trial.observations)
                app.trial.command("grab magnetic-leg")
                app.send(app.trial.observations)
                started=time.monotonic();durations=[];lags=[];intervals=[];previous=None
                rss_before=rss_bytes()
                for i in range(updates_per_rate):
                    deadline=started+i/rate
                    time.sleep(max(0,deadline-time.monotonic()))
                    arrival=time.monotonic()
                    if previous is not None:intervals.append(arrival-previous)
                    previous=arrival
                    app.trial.command("move 0.001 0 0")
                    begin=time.monotonic()
                    app.send(app.trial.observations,compact_ack=True)
                    finished=time.monotonic()
                    durations.append(1000*(finished-begin))
                    lags.append(1000*max(0,finished-deadline))
                after=rss_bytes()
                logs=[json.loads(line) for line in (app.folder/"events.jsonl").read_text(encoding="utf-8").splitlines()]
                wire=[row for row in logs if row.get("kind")=="http" and row.get("route") in
                      ("integrated-token","integrated-delta","integrated-checkpoint")]
                ordered=sorted(durations)
                results.append({"input_rate_hz":rate,"scheduled_updates":updates_per_rate,
                    "processed_updates":len(durations),"median_send_ms":round(statistics.median(durations),3),
                    "p95_send_ms":round(ordered[min(len(ordered)-1,int(.95*len(ordered)))],3),
                    "max_send_ms":round(max(durations),3),
                    "mean_arrival_interval_ms":round(1000*statistics.mean(intervals),3) if intervals else None,
                    "max_schedule_lag_ms":round(max(lags),3),
                    "updates_later_than_next_deadline":sum(x>1000/rate for x in durations),
                    "http_body_bytes":sum(row["body_bytes"] for row in wire),
                    "rss_before_bytes":rss_before,"rss_after_bytes":after,
                    "final_sequence":app.integrated_view["sequence"],
                    "limitations":["synthetic PC workbench","localhost","synchronous input scheduler","no Unity or remote network"]})
            finally:app.stop()
    return {"schema":"integrated-scene-scheduled-frequency-benchmark/1",
            "updates_per_rate":updates_per_rate,"results":results}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",default="docs/integrated-update-frequency-20261216.json")
    args=parser.parse_args()
    output=ROOT/args.output
    if output.exists():raise FileExistsError(f"refusing to overwrite {output}")
    result=run()
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False,indent=2))
