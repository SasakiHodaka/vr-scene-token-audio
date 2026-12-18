"""Run frozen 60-case regression questions through the production interpreter.

Gold labels are read only after interpretation, by this scoring adapter. They
are never passed to scene_token_interpreter.interpret_scene_token.
"""
import json
from pathlib import Path
import sys

TOOLS=Path(__file__).resolve().parent
ROOT=TOOLS.parent
sys.path.insert(0,str(TOOLS))
from integrated_scenario_matrix import build_token
from scene_token_detail_protocol import apply_detail_response, fulfill_from_archive, make_detail_request, wire_bytes
from scene_token_interpreter import answer_evaluation_question

FIXTURE=ROOT/"docs/fixtures/integrated-scene-scenarios-holdout-v3"
OUT=FIXTURE/"results/shared-interpreter-regression-7.json"
CONDITIONS={
    "B_base":dict(history=False,situation=False,detail=False,rank=1),
    "C_base_history":dict(history=True,situation=False,detail=False,rank=2),
    "D_situation":dict(history=True,situation=True,detail=False,rank=3),
    "E_on_demand":dict(history=True,situation=True,detail=False,rank=4),
    "F_all_observations":dict(history=True,situation=True,detail=True,rank=4),
}
MINIMUM={"B_base":1,"C_base_history":2,"D_situation":3,"E_on_demand":4,"F_all_observations":4}


def run():
    case_doc=json.loads((FIXTURE/"cases.json").read_text(encoding="utf-8"))
    answers=json.loads((FIXTURE/"answers.json").read_text(encoding="utf-8"))["cases"]
    rows=[]
    for name,options in CONDITIONS.items():
        for case in case_doc["cases"]:
            token=build_token(case,history=options["history"],situation=options["situation"],detail=options["detail"])
            input_bytes=len(json.dumps(token,ensure_ascii=False,sort_keys=True,separators=(",",":" )).encode("utf-8"))
            request_bytes=0
            if name=="E_on_demand" and case["query"].get("detail_query"):
                preliminary=answer_evaluation_question(token,case["query"])
                if preliminary["result"] is None:
                    query=case["query"]["detail_query"]
                    request=make_detail_request(token,("events",),query=query)
                    archive={"session_id":token["identity"]["session_id"],"sequence":token["identity"]["sequence"],
                             "source":{"scene":{"events":case["layers"]["detail_events"]},"speech":None,"f2":{}}}
                    response=fulfill_from_archive(request,archive)
                    token=apply_detail_response(token,request,response)
                    request_bytes=wire_bytes(request)+wire_bytes(response)
            predicted=answer_evaluation_question(token,case["query"])
            gold=answers[case["case_id"]]
            fundamental=gold.get("abstain",False)
            can_answer=(not fundamental and options["rank"]>=MINIMUM[gold["minimum_condition"]])
            expected_abstain=fundamental or not can_answer
            abstained=predicted["result"] is None
            matches=(not abstained and predicted["result"]==gold["result"] and
                     set(gold.get("evidence",[])).issubset(predicted["evidence"]))
            rows.append({"condition":name,"case_id":case["case_id"],"predicted":predicted,
                         "correct":(expected_abstain and abstained) or (can_answer and matches),
                         "answerable":can_answer,"appropriate_info_abstention":expected_abstain and abstained and not fundamental,
                         "appropriate_fundamental_abstention":expected_abstain and abstained and fundamental,
                         "inappropriate_abstention":can_answer and abstained,
                         "unwarranted_assertion":expected_abstain and not abstained,
                         "bytes":input_bytes+request_bytes,"detail_exchange_bytes":request_bytes})
    summary={}
    for name in CONDITIONS:
        group=[row for row in rows if row["condition"]==name]
        answerable=[row for row in group if row["answerable"]]
        summary[name]={"correct_total_including_safe_abstention":sum(row["correct"] for row in group),
                       "correct_answers":sum(row["answerable"] and row["predicted"]["result"] is not None and row["correct"] for row in group),
                       "answerable_cases":len(answerable),"case_count":len(group),
                       "appropriate_information_limited_abstention":sum(row["appropriate_info_abstention"] for row in group),
                       "appropriate_fundamental_abstention":sum(row["appropriate_fundamental_abstention"] for row in group),
                       "inappropriate_abstention":sum(row["inappropriate_abstention"] for row in group),
                       "unwarranted_assertion":sum(row["unwarranted_assertion"] for row in group),
                       "total_bytes":sum(row["bytes"] for row in group),
                       "detail_exchange_bytes":sum(row["detail_exchange_bytes"] for row in group)}
    report={"schema":"scene-token-shared-interpreter-regression/1",
            "status":"existing_synthetic_holdout_used_as_regression_after_runtime_integration; not new evaluation",
            "interpreter":"Tools/scene_token_interpreter.py used by production receiver and this evaluator adapter",
            "case_count":len(case_doc["cases"]),"condition_summary":summary,"rows":rows,
            "limitations":["author-created synthetic regression set","no human or third-party annotation",
                           "A legacy projection omitted because the production interpreter consumes integrated tokens",
                           "structured question projection is separate from approved work instructions"]}
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite {OUT}")
    OUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    return report


if __name__=="__main__":
    run()
