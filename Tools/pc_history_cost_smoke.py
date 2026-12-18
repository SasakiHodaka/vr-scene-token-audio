"""Development smoke for long synthetic history archive load and detail lookup."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from statistics import median
from time import perf_counter
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import scene_token_detail_protocol as detail
import pc_support_loop as loop


def history(count,session):
    return [{"event_id":f"{session}/{i}",
        "kind":"operation" if i%5==0 else "pose","object_id":f"part-{i%12}",
        "target_id":f"mount-{i%8}","action":"attach" if i%5==0 else "observe",
        "time_s":i/20,"sequence":i,"reason":"synthetic history event",
        "position":{"x":i/1000,"y":0.0,"z":0.0},"rotation":{"x":0.0,"y":0.0,"z":0.0,"w":1.0}}
        for i in range(1,count+1)]


def full_projection(rows):
    return [{key:value for key,value in {
        "event_id":row.get("event_id"),"event_type":row.get("action") or row.get("kind"),
        "kind":row.get("kind"),"part_id":row.get("object_id"),
        "target_id":row.get("target_id"),"action":row.get("action"),
        "time_s":row.get("observed_at_s"),"sequence":row.get("sequence"),
        "reason":row.get("reason"),"position":row.get("position"),
        "rotation":row.get("rotation")}.items() if value is not None} for row in rows]


def measure(count,repetitions,window=100):
    session=f"history-{count}"
    archive={"session_id":session,"sequence":count,"earliest_sequence":1,
        "complete_through_sequence":count,"history_complete":True,
        "source":{"scene":{"events":history(count,session)},"speech":None,"f2":{}}}
    encoded=json.dumps(archive,ensure_ascii=False,separators=(",",":"))
    request_base={"schema":"scene-token-detail-request/1","session_id":session,
        "token_id":f"{session}/token-{count}","sequence":count,"fields":["events"],
        "query":{"event_type":"operation","part_id":"part-0","after_sequence":max(0,count-window),
                 "at_or_before_sequence":count,"fields":["event_id","event_type","part_id","sequence"]}}
    request=dict(request_base,request_id=detail._request_id(request_base))
    restore_ms=[];full_lookup_ms=[];bounded_lookup_ms=[];hits=0
    for _ in range(repetitions):
        started=perf_counter()
        recovered=json.loads(encoded)
        restore_ms.append((perf_counter()-started)*1000)
        source_rows=recovered["source"]["scene"]["events"]
        started=perf_counter()
        full_archive={**recovered,"source":{**recovered["source"],"scene":{
            "events":full_projection(source_rows)}}}
        full_response=detail.fulfill_from_archive(request,full_archive)
        full_lookup_ms.append((perf_counter()-started)*1000)
        started=perf_counter()
        bounded_archive={**recovered,"source":{**recovered["source"],"scene":{
            "events":loop.detail_archive_events(source_rows,request)}}}
        response=detail.fulfill_from_archive(request,bounded_archive)
        bounded_lookup_ms.append((perf_counter()-started)*1000)
        if response!=full_response:
            raise AssertionError("bounded detail lookup differs from the complete-history response")
        hits=len(response["fields"]["events"])
    return {"events":count,"archive_json_bytes":len(encoded.encode("utf-8")),
        "query":f"operation AND part-0 over final {window} sequence values",
        "query_window_events":min(window,count),
        "matches":hits,"repetitions":repetitions,
        "archive_restore_median_ms":round(median(restore_ms),4),
        "full_projection_lookup_median_ms":round(median(full_lookup_ms),4),
        "bounded_projection_lookup_median_ms":round(median(bounded_lookup_ms),4),
        "lookup_reduction_pct":round(100*(1-median(bounded_lookup_ms)/max(1e-9,median(full_lookup_ms))),2),
        "detail_response_bytes":len(json.dumps(response,ensure_ascii=False,separators=(",",":")).encode("utf-8")),
        "coverage_complete":response["coverage"]["complete"]}


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--repetitions",type=int,default=5)
    args=p.parse_args()
    if not 1<=args.repetitions<=100:p.error("--repetitions must be 1..100")
    output=args.output.resolve()
    if output.exists():p.error(f"refusing to overwrite: {output}")
    result={"schema":"pc-history-cost-smoke/1","started_utc":datetime.now(timezone.utc).isoformat(),
        "provenance":"synthetic_development_data","runtime":"CPython",
        "method":"same synthetic archive and request; compare full event projection against bounded production sequence-window projection and assert response equivalence",
        "cases":[measure(n,args.repetitions) for n in (1000,10000,50000)]
                +[measure(50000,args.repetitions,w) for w in (10,1000)],
        "limitations":["not a Quest or Unity measurement","synthetic event distribution",
            "does not measure network transfer, physical disk, or receiver apply_detail_response",
            "development smoke only; not final research evaluation"]}
    result["finished_utc"]=datetime.now(timezone.utc).isoformat()
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
