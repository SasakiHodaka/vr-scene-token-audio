"""Measure local HTTP framing overhead for synthetic Scene Token actions."""
import argparse
from datetime import datetime, timezone
import json
from math import ceil
from pathlib import Path
from statistics import median
import tempfile
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"Tools"))
import pc_support_loop as loop


def distribution(values):
    ordered=sorted(values)
    return {"min":ordered[0],"median":median(ordered),
            "p95":ordered[max(0,ceil(.95*len(ordered))-1)],"max":ordered[-1]}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--requests",type=int,default=100)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if not 1<=args.requests<=1000:
        parser.error("--requests must be in 1..1000")
    output=args.output.resolve()
    if output.exists():
        parser.error(f"refusing to overwrite: {output}")
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="scene-token-http-overhead-") as temp:
        app=loop.Session(Path(temp)/"session",infer=None)
        try:
            app.start()
            app.send(app.trial.observations)
            started=datetime.now(timezone.utc).isoformat()
            sequence_start=app.integrated_token["identity"]["sequence"]
            for _ in range(args.requests):
                app.request("move",{"command":"wait","version":app.version})
            rows=[json.loads(line) for line in (app.folder/"events.jsonl").read_text(encoding="utf-8").splitlines()]
            metrics=[row for row in rows if row.get("kind")=="http" and row.get("route")=="move"]
            if len(metrics)!=args.requests:
                raise RuntimeError(f"expected {args.requests} move metrics, got {len(metrics)}")
            req_body=sum(row["request_body_bytes"] for row in metrics)
            resp_body=sum(row["response_body_bytes"] for row in metrics)
            req_headers=sum(row["request_header_bytes"] for row in metrics)
            resp_headers=sum(row["response_header_bytes"] for row in metrics)
            result={"schema":"pc-http-overhead-smoke/1","started_utc":started,
                "finished_utc":datetime.now(timezone.utc).isoformat(),
                "provenance":"synthetic_pc_workbench","execution_mode":"localhost_http_no_tls",
                "scenario":"sequential_wait_actions","requests":len(metrics),
                "session_id":app.integrated_token["identity"]["session_id"],
                "sequence_start":sequence_start,
                "sequence_end":app.integrated_token["identity"]["sequence"],
                "work_definition":{"id":app.workflow_definition.definition_id or None,
                                   "version":app.workflow_definition.version or None},
                "bytes":{"request_body":req_body,"response_body":resp_body,
                         "http_headers":req_headers+resp_headers,
                         "request_headers":req_headers,"response_headers":resp_headers,
                         "http_total":req_body+resp_body+req_headers+resp_headers,
                         "header_fraction":(req_headers+resp_headers)/max(1,req_body+resp_body)},
                "per_request":{"request_body_bytes":distribution([r["request_body_bytes"] for r in metrics]),
                    "response_body_bytes":distribution([r["response_body_bytes"] for r in metrics]),
                    "http_header_bytes":distribution([r["http_header_bytes"] for r in metrics]),
                    "http_total_bytes":distribution([r["http_wire_bytes"] for r in metrics]),
                    "roundtrip_ms":distribution([r["elapsed_ms"] for r in metrics])},
                "limitations":["TCP/IP framing is excluded","TLS is not enabled",
                    "localhost is not a LAN measurement","synthetic workbench actions are not VR operations"]}
            output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            print(json.dumps(result,ensure_ascii=False,indent=2))
        finally:
            app.stop()

if __name__=="__main__":
    main()
