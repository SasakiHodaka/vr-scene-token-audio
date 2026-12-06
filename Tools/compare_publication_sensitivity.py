"""Probe how additional process observations affect hybrid publication schedules."""
import argparse
from hashlib import sha256
from pathlib import Path
from bisect import bisect_right

from compare_integrated_composition import analyze
from unity_observation_pipeline import encode, read_observations


def variants(records):
    yield "recorded", 0, records
    end = records[-1]["observed_at_s"]
    templates = [e for e in records if e["kind"]=="process"]
    timestamps = [e["observed_at_s"] for e in templates]
    # Start after the initial observations so every synthetic sample can copy a known source.
    start = timestamps[0]
    for shape,number in (("spread",25),("spread",100),("spread",400),("burst",100)):
        left, right = (start,end) if shape=="spread" else (max(start,end-1),end)
        inserted = []
        for i in range(number):
            at = left+(right-left)*(i+.5)/number
            root = templates[bisect_right(timestamps,at)-1]
            inserted.append({**root,"observed_at_s":at,"event_id":f"sensitivity/{shape}/{number}/{i}"})
        # Keep the joint observation order. Inserted records are synthetic repeated observations,
        # and are never passed off as SDK notifications or written to the source log.
        merged = sorted([*records,*inserted],key=lambda e:e["observed_at_s"])
        yield shape,number,[{**e,"sequence":i} if e["kind"] in {"operation","process"} else e
                            for i,e in enumerate(merged,1)]


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    cases=[]
    for shape,count,records in variants(read_observations(args.source)):
        result=analyze(records)
        cases.append(dict(shape=shape,added_process_observations=count,**result))
        for form in ("history","snapshot"):
            baseline=next(r for r in result["candidates"] if r["id"]==f"periodic-1s/{form}")
            hybrid=next(r for r in result["candidates"] if r["id"]==f"1s+process/{form}")
            print(shape,count,form,baseline["frames"],hybrid["frames"],baseline["json_bytes"],
                  hybrid["json_bytes"],round(100*(hybrid["json_bytes"]/baseline["json_bytes"]-1),4),
                  "front",result["decisions"]["progress-and-count"]["pareto"])
    with args.output.open("xb") as f:
        f.write(encode({"source_sha256":sha256(args.source.read_bytes()).hexdigest(),
                        "scope":"Only recorded case is actual capture. Repeated observations probe notification cadence.",
                        "cases":cases}))
