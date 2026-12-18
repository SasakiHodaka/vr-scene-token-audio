"""Run integrated-token holdout regression through the shared runtime engine."""
import json
from pathlib import Path
import subprocess
import sys
from collections import Counter

TOOLS=Path(__file__).resolve().parent
ROOT=TOOLS.parent
sys.path.insert(0,str(TOOLS))
from integrated_scenario_matrix import build_token

FIXTURE=ROOT/"docs/fixtures/integrated-scene-scenarios-holdout-v3"
OUT=FIXTURE/"results/operational-receiver-regression-7.json"
CONDITIONS={
    "B_base":dict(history=False,situation=False,detail=False),
    "C_base_history":dict(history=True,situation=False,detail=False),
    "D_situation":dict(history=True,situation=True,detail=False),
    "E_on_demand_before_parent_retrieval":dict(history=True,situation=True,detail=False),
    "F_all_observations":dict(history=True,situation=True,detail=True),
}


def run():
    if OUT.exists(): raise FileExistsError(OUT)
    cases=json.loads((FIXTURE/"cases.json").read_text(encoding="utf-8"))["cases"]
    tokens=[]; metadata=[]
    for condition,kwargs in CONDITIONS.items():
        for case in cases:
            tokens.append(build_token(case,**kwargs)); metadata.append((condition,case["case_id"]))
    source=TOOLS/"scene_token_integrated_receiver.py"
    payload="".join(json.dumps(token,ensure_ascii=False,separators=(",",":"))+"\n" for token in tokens)
    p=subprocess.run([sys.executable,"-B",str(source)],input=payload,text=True,encoding="utf-8",capture_output=True,timeout=30,check=True)
    outputs=[json.loads(line) for line in p.stdout.splitlines()]
    if len(outputs)!=len(metadata): raise RuntimeError("standalone receiver output count mismatch")
    rows=[]
    for (condition,case_id),output in zip(metadata,outputs):
        candidate=output.get("support_candidate",{})
        interpretation=output.get("interpretation",{})
        understanding=interpretation.get("understanding",{})
        issues=understanding.get("issues",{})
        detected_issue=(any(row.get("status")=="offset_detected" for row in
                            list(issues.get("position_offsets",{}).values())+
                            list(issues.get("orientation_offsets",{}).values()))
                        or bool(issues.get("repeated_failures"))
                        or issues.get("latest_rejection") is not None
                        or (type(issues.get("idle_duration_s")) in (int,float) and issues["idle_duration_s"]>=10)
                        or (isinstance(issues.get("speech_operation_relation"),dict)
                            and issues["speech_operation_relation"].get("status")=="conflict"))
        rows.append({"condition":condition,"case_id":case_id,"status":candidate.get("status"),
                     "specificity_level":candidate.get("specificity_level"),
                     "part_id":candidate.get("part_id"),"suggested_position_m":candidate.get("suggested_position_m"),
                     "cause_status":candidate.get("cause_status"),
                     "detail_request":output.get("detail_request"),
                     "support_decision":interpretation.get("support_decision"),
                     "current_state_status":understanding.get("current_state",{}).get("status"),
                     "operation_history_status":understanding.get("operation_history",{}).get("status"),
                     "workflow_status":understanding.get("workflow",{}).get("status"),
                     "issue_detection_status":understanding.get("issue_detection_status"),
                     "issue_detected":detected_issue,
                     "interpretation_fact":interpretation.get("fact"),
                     "missing_information":interpretation.get("missing_information",[]),
                     "error":output.get("error")} )
    summary={}
    for name in CONDITIONS:
        group=[row for row in rows if row["condition"]==name]
        summary[name]={"case_count":len(group),"status_counts":dict(Counter(row["status"] for row in group)),
                       "specificity_counts":dict(Counter(str(row["specificity_level"]) for row in group)),
                       "support_decisions":dict(Counter(row["support_decision"] for row in group)),
                       "current_state_status":dict(Counter(row["current_state_status"] for row in group)),
                       "operation_history_status":dict(Counter(row["operation_history_status"] for row in group)),
                       "workflow_status":dict(Counter(row["workflow_status"] for row in group)),
                       "cases_with_detected_issue":sum(row["issue_detected"] for row in group),
                       "detail_request_count":sum(row["detail_request"] is not None for row in group),
                       "errors":sum(bool(row["error"]) for row in group)}
    result={"schema":"operational-integrated-receiver-regression/3",
            "status":"synthetic_regression_through_shared_runtime_interpreter; not an independent accuracy result",
            "process":"Tools/scene_token_integrated_receiver.py",
            "shared_engine":"Tools/scene_token_interpreter.py",
            "case_count":len(cases),"summary":summary,"rows":rows,
            "limitations":["author-created synthetic scenarios", "E rows are before parent HTTP detail retrieval",
                            "support-candidate generation is not an accuracy score; score labels are not passed to the receiver",
                            "not human, third-party, Unity, two-device, or Quest evaluation"]}
    OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=="__main__": run()
