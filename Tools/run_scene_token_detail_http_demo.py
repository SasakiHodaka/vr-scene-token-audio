"""Persist one synthetic PC-workbench detail HTTP exchange for inspection."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

TOOLS=Path(__file__).resolve().parent
ROOT=TOOLS.parent
sys.path.insert(0,str(TOOLS))
import pc_support_loop as loop  # noqa: E402

OUT=ROOT/"docs/fixtures/integrated-scene-scenarios-holdout-v3/results/detail-http-demo-run-1.json"


def main():
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite {OUT}")
    with tempfile.TemporaryDirectory(prefix="scene-token-detail-http-") as tmp:
        app=loop.Session(Path(tmp)/"session",infer=None)
        try:
            endpoint=app.start()
            app.send(app.trial.observations)
            app.trial.command("grab magnetic-leg")
            app.send(app.trial.observations)
            token=app.integrated_token
            query={"event_type":"grab","part_id":"magnetic-leg",
                   "at_or_before_sequence":token["identity"]["sequence"],
                   "fields":["event_id","event_type","part_id","action","sequence","time_s"]}
            client=TOOLS/"scene_token_detail_http_client.py"
            payload=json.dumps({"token":token,"query":query},ensure_ascii=False,separators=(",",":"))
            completed=subprocess.run([sys.executable,"-B",str(client),"--url",endpoint],input=payload,
                                     text=True,encoding="utf-8",capture_output=True,timeout=8,check=True)
            client_result=json.loads(completed.stdout)
            events=[json.loads(line) for line in (app.folder/"events.jsonl").read_text(encoding="utf-8").splitlines()]
            route=[row for row in events if row.get("kind")=="detail_exchange"][-1]
            doc={"schema":"scene-token-detail-http-demo/1","status":"synthetic_pc_workbench_loopback_process_exchange",
                 "request":client_result["request"],"response":client_result["response"],
                 "returned_event_count":len(client_result["response"]["fields"]["events"]),
                 "request_bytes":client_result["request_bytes"],"response_bytes":client_result["response_bytes"],
                 "round_trip_bytes":client_result["round_trip_bytes"],"client_http_elapsed_ms":client_result["http_elapsed_ms"],
                 "server_processing_ms":route["elapsed_ms"],"enriched_detail_status":client_result["enriched_token"]["layers"]["on_demand_detail"]["events"]["status"],
                 "limitations":["synthetic PC workbench", "localhost only", "not consumed by runtime support interpretation", "not two-device network measurement"]}
            OUT.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            print(json.dumps({key:doc[key] for key in ("status","returned_event_count","request_bytes","response_bytes","round_trip_bytes","client_http_elapsed_ms","server_processing_ms","enriched_detail_status")},ensure_ascii=False,indent=2))
        finally:
            app.stop()


if __name__=="__main__":
    main()
