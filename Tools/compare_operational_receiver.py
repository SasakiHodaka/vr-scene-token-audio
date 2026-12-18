"""Run the real standalone integrated-token receiver on the synthetic matrix.

This records operational receiver outputs separately from the structured oracle
used in the information-availability study. It is not human/LLM effectiveness.
"""
import json
from pathlib import Path
import subprocess
import sys
from collections import Counter

TOOLS=Path(__file__).resolve().parent
ROOT=TOOLS.parent
sys.path.insert(0,str(TOOLS))
from integrated_scenario_matrix import build_token  # noqa: E402

FIXTURE=ROOT/"docs/fixtures/integrated-scene-scenarios-holdout-v3"
OUT=FIXTURE/"results/operational-receiver-run-1.json"
CONDITIONS={
    "B_base":dict(history=False,situation=False,detail=False),
    "C_base_history":dict(history=True,situation=False,detail=False),
    "D_situation":dict(history=True,situation=True,detail=False),
    # The real receiver is intentionally given only the token. No archive lookup
    # is hidden here; this row measures the pre-retrieval E state.
    "E_on_demand_before_retrieval":dict(history=True,situation=True,detail=False),
    "F_all_observations":dict(history=True,situation=True,detail=True),
}


def run():
    cases=json.loads((FIXTURE/"cases.json").read_text(encoding="utf-8"))["cases"]
    inputs=[]; metadata=[]
    for name,options in CONDITIONS.items():
        for case in cases:
            inputs.append(build_token(case,**options))
            metadata.append({"condition":name,"case_id":case["case_id"]})
    script=TOOLS/"scene_token_integrated_receiver.py"
    payload="".join(json.dumps(token,ensure_ascii=False,separators=(",",":"))+"\n" for token in inputs)
    completed=subprocess.run([sys.executable,"-B",str(script)],input=payload,text=True,encoding="utf-8",
                             capture_output=True,timeout=30,check=True)
    rows=[json.loads(line) for line in completed.stdout.splitlines()]
    if len(rows)!=len(metadata):
        raise RuntimeError(f"receiver returned {len(rows)} rows for {len(metadata)} tokens")
    groups={}
    for meta,result in zip(metadata,rows):
        row={**meta,"receiver_status":result.get("support_candidate",{}).get("status","error"),
             "specificity_level":result.get("support_candidate",{}).get("specificity_level"),
             "evidence_ids":result.get("support_candidate",{}).get("evidence_ids",[]),
             "interpretation_fact":result.get("interpretation",{}).get("fact"),
             "missing_information":result.get("interpretation",{}).get("missing_information",[]),
             "error":result.get("error")}
        groups.setdefault(meta["condition"],[]).append(row)
    summary={name:{"case_count":len(rows),"candidate_status_counts":dict(Counter(x["receiver_status"] for x in rows)),
                   "specificity_level_counts":dict(Counter(str(x["specificity_level"]) for x in rows)),
                   "error_count":sum(bool(x["error"]) for x in rows)} for name,rows in groups.items()}
    result={"schema":"operational-integrated-receiver-matrix/1",
            "status":"standalone_receiver_process_observed; not an efficacy score",
            "process":"Tools/scene_token_integrated_receiver.py",
            "input":"integrated Scene Token only; no gold answers/archive/sender log",
            "case_count":len(cases),"conditions":summary,"rows":[x for values in groups.values() for x in values],
            "limitations":["synthetic author-created holdout", "no legacy A because this process accepts integrated schema only",
                           "E row is before any detail retrieval; no query was made in this matrix",
                           "not a human or LLM support-quality evaluation"]}
    OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return summary


if __name__=="__main__":
    print(json.dumps(run(),ensure_ascii=False,indent=2))
