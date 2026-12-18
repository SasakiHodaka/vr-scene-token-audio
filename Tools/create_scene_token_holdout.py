"""Create an author-made synthetic holdout after the dev protocol is frozen.

This intentionally does not modify the frozen evaluator or development fixture.
It exercises varied parameters and evidence patterns, but remains synthetic and
author-created rather than a third-party independent evaluation.
"""
from copy import deepcopy
import json
from pathlib import Path
import sys

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
from integrated_scenario_matrix import evaluate  # noqa: E402

OUT = ROOT / "docs/fixtures/integrated-scene-scenarios-holdout-v3"
PARTS = ["clamp-D", "bolt-K", "gear-R", "hinge-M", "rotor-Q"]
TYPES = [
    "normal_part_operation", "wrong_part_selection", "attachment_position_error",
    "attachment_orientation_error", "operation_order_error", "repeated_failure",
    "work_stall", "ambiguous_deictic_speech", "speech_operation_target_conflict",
    "multiple_unresolved_speech_targets", "past_operation_query", "post_support_work_result",
]
MINIMUM = ["B_base", "B_base", "D_situation", "D_situation", "C_base_history",
           "C_base_history", "C_base_history", "D_situation", "D_situation",
           "F_all_observations", "E_on_demand", "D_situation"]


def _ids(case, i):
    cid = case["case_id"]
    case["scenario"] = case["scenario"] + f"_holdout_{i+1}"
    for layer_name in ("history", "situation"):
        layer = case["layers"][layer_name]
        layer["evidence_ids"] = [f"{cid}/evidence-{j+1}" for j, _ in enumerate(layer.get("evidence_ids", []))]
        speech = layer.get("speech")
        if speech:
            if speech.get("event_id"):
                speech["event_id"] = f"{cid}/speech-{i+1}"
            speech["evidence_ids"] = [f"{cid}/speech-context-{i+1}-{j+1}" for j, _ in enumerate(speech.get("evidence_ids", []))]
    for j, event in enumerate(case["layers"]["detail_events"]):
        event["event_id"] = f"{cid}/event-{i+1}-{j+1}"


def _case_for(template, index):
    case = deepcopy(template)
    i = index
    old_cid = case["case_id"]
    cid = f"H{index+1:02d}"
    case["case_id"] = cid
    q, layers = case["query"], case["layers"]
    base, history, situation = layers["base"], layers["history"], layers["situation"]
    part = PARTS[i % len(PARTS)]
    if q["kind"] == "restore_pose":
        q["part_id"] = part
        base["parts"] = {part: {"position_m": [round(.08+.11*i, 3), round(.17+.03*(i%4), 3), round(.24-.02*(i%3), 3)],
                                "yaw_deg": (i*37)%360, "attached": bool(i%2)}}
    elif q["kind"] == "wrong_selection":
        q["required_part"], base["selected_part"] = part, PARTS[(i+2)%len(PARTS)]
        if i % 5 == 3:
            base["selected_part"] = part  # correct selection: a negative control
    elif q["kind"] == "position_error":
        q["part_id"] = part
        actual = [round(.1+.017*i, 3), round(.2+.009*(i%4), 3), round(.3-.01*(i%3), 3)]
        target = list(actual)
        target[i%3] = round(target[i%3] + (.025 if i % 5 != 4 else .004), 3)
        base["parts"] = {part: {"position_m": actual}}
        situation["relations"] = {"target_positions_m": {part: target}, "evidence_ids": [f"{cid}/position-rule-{i+1}"]}
        q["tolerance_m"] = .01
    elif q["kind"] == "orientation_error":
        q["part_id"] = part
        actual, target = (i*19)%360, (i*19+ (90 if i%2==0 else 12))%360
        base["parts"] = {part: {"yaw_deg": actual}}
        situation["relations"] = {"target_yaw_deg": {part: target}, "evidence_ids": [f"{cid}/orientation-rule-{i+1}"]}
        q["tolerance_deg"] = 5
    elif q["kind"] == "order_check":
        order = [part, PARTS[(i+1)%5], PARTS[(i+3)%5]]
        q["expected_order"] = [order[0], order[2], order[1]]
        history["operation_order"] = order
        history["evidence_ids"] = [f"{cid}/order-{j+1}" for j in range(3)]
    elif q["kind"] == "failure_count":
        q["part_id"] = part
        q["repeat_threshold"] = 2 + i%3
        history["failure_counts"] = {part: q["repeat_threshold"] + (i%2)}
        history["evidence_ids"] = [f"{cid}/fail-{j+1}" for j in range(history["failure_counts"][part])]
    elif q["kind"] == "stall_check":
        duration = 35 + 17*i
        base["observed_at_s"] = float(500 + i*100)
        history["latest_event"] = {"event_id": f"{cid}/last-action", "action": "inspect" if i%2 else "move",
                                    "at_s": base["observed_at_s"]-duration}
        q["threshold_s"] = 30 if i % 5 != 4 else duration+1  # one active negative control
    elif q["kind"] == "speech_target":
        speech = situation["speech"]
        speech["text"] = ["これが届かない", "それを固定できない", "ここが合わない", "この部品が違う", "こちらが動かない"][i % 5]
        speech["held_parts"] = [part]
        speech["evidence_ids"] = [f"{cid}/grab-observation-{i+1}"]
        speech["event_id"] = f"{cid}/utterance-{i+1}"
    elif q["kind"] == "speech_target_conflict":
        speech = situation["speech"]
        speech["attention_target"], speech["operation_target"] = PARTS[i%5], PARTS[(i+1)%5]
        speech["evidence_ids"] = [f"{cid}/gaze-{i+1}", f"{cid}/operation-{i+1}"]
    elif q["kind"] == "speech_target" and situation.get("speech", {}).get("ambiguous"):
        pass
    elif q["kind"] == "past_operation":
        q["part_id"] = part
        cutoff = 6+i
        q["at_or_before_sequence"] = cutoff
        q["detail_query"].update(part_id=part, at_or_before_sequence=cutoff)
        q["detail_query"]["fields"] = ["event_id", "event_type", "part_id", "action", "sequence", "time_s"]
        layers["detail_events"] = [
            {"event_id": f"{cid}/old-{i+1}", "event_type": "operation", "part_id": part,
             "action": "attach", "sequence": cutoff-2, "time_s": float(20+i)},
            {"event_id": f"{cid}/newer-other-{i+1}", "event_type": "operation", "part_id": PARTS[(i+2)%5],
             "action": "attach", "sequence": cutoff, "time_s": float(22+i)},
            {"event_id": f"{cid}/future-{i+1}", "event_type": "operation", "part_id": part,
             "action": "attach", "sequence": cutoff+2, "time_s": float(24+i)},
        ]
    elif q["kind"] == "support_result":
        support_id = f"support-holdout-{i+1}"
        q["support_id"] = support_id
        base["parts"] = {part: {"attached": True}}
        situation["support"] = {"support_id": support_id, "target_part": part,
                                 "instruction_status": "approved", "result": "applied",
                                 "evidence_ids": [f"{cid}/approval-{i+1}", f"{cid}/result-{i+1}"]}
    def remap(value):
        if isinstance(value, dict):
            for key, child in list(value.items()):
                value[key] = remap(child)
            return value
        if isinstance(value, list):
            return [remap(child) for child in value]
        if isinstance(value, str) and value.startswith(old_cid + "/"):
            return cid + value[len(old_cid):]
        return value
    case = remap(case)
    _ids(case, i)
    return case


def _independent_templates():
    """Freshly authored archetypes; no development-case objects are copied."""
    return [
        {"case_id":"T01","scenario":"pose_snapshot","query":{"kind":"restore_pose","part_id":"clamp-D"},
         "layers":{"base":{"observed_at_s":12.0,"parts":{"clamp-D":{"position_m":[.1,.2,.3],"yaw_deg":15,"attached":False}}},"history":{},"situation":{},"detail_events":[]}},
        {"case_id":"T02","scenario":"part_selection_check","query":{"kind":"wrong_selection","required_part":"bolt-K"},
         "layers":{"base":{"observed_at_s":14.0,"selected_part":"nut-K"},"history":{},"situation":{},"detail_events":[]}},
        {"case_id":"T03","scenario":"socket_alignment_check","query":{"kind":"position_error","part_id":"gear-R","tolerance_m":.01},
         "layers":{"base":{"observed_at_s":16.0,"parts":{"gear-R":{"position_m":[.2,.3,.4]}}},"history":{},"situation":{"relations":{"target_positions_m":{"gear-R":[.2,.3,.45]},"evidence_ids":["T03/requirement"]}},"detail_events":[]}},
        {"case_id":"T04","scenario":"rotational_alignment_check","query":{"kind":"orientation_error","part_id":"rotor-Q","tolerance_deg":5},
         "layers":{"base":{"observed_at_s":18.0,"parts":{"rotor-Q":{"yaw_deg":10}}},"history":{},"situation":{"relations":{"target_yaw_deg":{"rotor-Q":100},"evidence_ids":["T04/requirement"]}},"detail_events":[]}},
        {"case_id":"T05","scenario":"assembly_dependency_order","query":{"kind":"order_check","expected_order":["frame-D","gear-R","cover-D"]},
         "layers":{"base":{"observed_at_s":20.0},"history":{"operation_order":["frame-D","cover-D","gear-R"],"evidence_ids":["T05/op1","T05/op2","T05/op3"]},"situation":{},"detail_events":[]}},
        {"case_id":"T06","scenario":"repeated_socket_rejection","query":{"kind":"failure_count","part_id":"hinge-M","repeat_threshold":3},
         "layers":{"base":{"observed_at_s":22.0},"history":{"failure_counts":{"hinge-M":4},"evidence_ids":["T06/f1","T06/f2","T06/f3","T06/f4"]},"situation":{},"detail_events":[]}},
        {"case_id":"T07","scenario":"no_recent_progress","query":{"kind":"stall_check","threshold_s":45},
         "layers":{"base":{"observed_at_s":140.0},"history":{"latest_event":{"event_id":"T07/last","action":"inspect","at_s":70.0}},"situation":{},"detail_events":[]}},
        {"case_id":"T08","scenario":"deictic_question_with_grasp","query":{"kind":"speech_target"},
         "layers":{"base":{"observed_at_s":30.0},"history":{},"situation":{"speech":{"text":"こっちを押し込めない","held_parts":["panel-N"],"event_id":"T08/utterance","evidence_ids":["T08/grasp"]}},"detail_events":[]}},
        {"case_id":"T09","scenario":"attention_and_hand_target_disagree","query":{"kind":"speech_target_conflict"},
         "layers":{"base":{"observed_at_s":32.0},"history":{},"situation":{"speech":{"text":"あちらを確認して","attention_target":"valve-P","operation_target":"tube-N","evidence_ids":["T09/gaze","T09/grasp"]}},"detail_events":[]}},
        {"case_id":"T10","scenario":"ambiguous_multi_candidate_utterance","query":{"kind":"speech_target"},
         "layers":{"base":{"observed_at_s":34.0},"history":{},"situation":{"speech":{"text":"これがおかしい","candidate_parts":["panel-L","panel-R"],"ambiguous":True,"evidence_ids":["T10/utterance"]}},"detail_events":[{"event_id":"T10/a","event_type":"attention","part_id":"panel-L","time_s":33.8},{"event_id":"T10/b","event_type":"attention","part_id":"panel-R","time_s":33.9}]}},
        {"case_id":"T11","scenario":"query_prior_installation","query":{"kind":"past_operation","part_id":"gear-R","action":"attach","at_or_before_sequence":9,
          "detail_query":{"event_type":"operation","part_id":"gear-R","at_or_before_sequence":9,"fields":["event_id","event_type","part_id","action","sequence","time_s"]}},
         "layers":{"base":{"observed_at_s":45.0},"history":{"operation_order":["gear-R"],"evidence_ids":["T11/summary"]},"situation":{},"detail_events":[{"event_id":"T11/e7","event_type":"operation","part_id":"gear-R","action":"attach","sequence":7,"time_s":25.0},{"event_id":"T11/e10","event_type":"operation","part_id":"gear-R","action":"release","sequence":10,"time_s":29.0}]}},
        {"case_id":"T12","scenario":"post_instruction_attachment_result","query":{"kind":"support_result","support_id":"aid-T12"},
         "layers":{"base":{"observed_at_s":48.0,"parts":{"bearing-V":{"attached":True}}},"history":{},"situation":{"support":{"support_id":"aid-T12","target_part":"bearing-V","instruction_status":"approved","result":"applied","evidence_ids":["T12/approval","T12/result"]}},"detail_events":[]}},
    ]


def _gold(case):
    q, base, history, situation = case["query"], case["layers"]["base"], case["layers"]["history"], case["layers"]["situation"]
    cid = case["case_id"]
    kind = q["kind"]
    if kind == "restore_pose":
        p, value = next(iter(base["parts"].items()))
        result, ev, level = {"status":"pose_restored", "part_id":p, **value}, [], 1
    elif kind == "wrong_selection":
        selected=q["required_part"] if q["required_part"]==base["selected_part"] else base["selected_part"]
        result={"status":"wrong_part_selected" if selected != q["required_part"] else "required_part_selected", "selected_part":selected, "required_part":q["required_part"]}; ev=[]; level=2
    elif kind == "position_error":
        p=q["part_id"]; target=situation["relations"]["target_positions_m"][p]
        actual=base["parts"][p]["position_m"]
        distance=sum((a-b)**2 for a,b in zip(actual,target))**.5
        if distance > q["tolerance_m"]:
            result={"status":"position_misaligned", "part_id":p, "suggested_position_m":target}; level=4
        else:
            result={"status":"position_aligned", "part_id":p}; level=1
        ev=situation["relations"]["evidence_ids"]
    elif kind == "orientation_error":
        p=q["part_id"]; target=situation["relations"]["target_yaw_deg"][p]
        result={"status":"orientation_misaligned", "part_id":p, "suggested_yaw_deg":target}; ev=situation["relations"]["evidence_ids"]; level=4
    elif kind == "order_check":
        result={"status":"order_mismatch", "observed_order":history["operation_order"]}; ev=history["evidence_ids"]; level=3
    elif kind == "failure_count":
        count=history["failure_counts"][q["part_id"]]
        result={"status":"repeated_failure" if count>=q["repeat_threshold"] else "failure_below_threshold", "part_id":q["part_id"], "count":count}; ev=history["evidence_ids"]; level=3
    elif kind == "stall_check":
        last=history["latest_event"]; duration=base["observed_at_s"]-last["at_s"]
        result={"status":"stalled" if duration>=q["threshold_s"] else "active", "duration_s":duration}; ev=[last["event_id"]]; level=3
    elif kind == "speech_target":
        speech=situation["speech"]
        if speech.get("ambiguous"):
            return {"result":None,"level":0,"evidence":speech["evidence_ids"],"abstain":True}
        result={"status":"speech_target","part_id":speech["held_parts"][0]}; ev=sorted(speech["evidence_ids"]+[speech["event_id"]]); level=1
    elif kind == "speech_target_conflict":
        speech=situation["speech"]; result={"status":"target_conflict","speech_target":speech["attention_target"],"operation_target":speech["operation_target"]}; ev=speech["evidence_ids"]; level=2
    elif kind == "past_operation":
        event=case["layers"]["detail_events"][0]
        result={"status":"past_operation_found","part_id":event["part_id"],"action":event["action"],"sequence":event["sequence"]}; ev=[event["event_id"]]; level=2
    else:
        support=situation["support"]; p=support["target_part"]
        result={"status":"support_applied","support_id":q["support_id"],"part_id":p}; ev=support["evidence_ids"]; level=2
    return {"result":result,"level":level,"evidence":sorted(ev)}


def main():
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite holdout: {OUT}")
    templates = _independent_templates()
    cases=[]; gold={}
    for scene_index, template in enumerate(templates):
        for replicate in range(5):
            idx=scene_index*5+replicate
            case=_case_for(template, idx)
            cases.append(case)
            row = _gold(case)
            row["minimum_condition"] = MINIMUM[scene_index]
            gold[case["case_id"]]=row
    case_doc={"schema":"integrated-scene-scenarios/1","status":"author_created_synthetic_holdout","cases":cases}
    answer_doc={"schema":"integrated-scene-scenario-answers/1","annotation_status":"author_created_synthetic_holdout_gold","cases":gold}
    summary=evaluate(cases, answer_doc, repeats=30)
    OUT.mkdir(parents=True)
    (OUT/"cases.json").write_text(json.dumps(case_doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (OUT/"answers.json").write_text(json.dumps(answer_doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (OUT/"results").mkdir()
    report={"schema":"integrated-scene-scenario-matrix-results/1","status":"author_created_synthetic_holdout_v3_not_third_party_independent",
            "case_count":len(cases),"scoring_protocol_manifest":"../integrated-scene-scenarios-dev-v3/frozen-manifest.json",
            "condition_summary":summary,
            "limitations":["synthetic cases authored in this project", "not human-subject or third-party evaluation",
                            "fixed deterministic rule evaluator, not AI model evaluation", "localhost/HTTP latency not measured by this matrix"]}
    (OUT/"results/run-1.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    readme=("# Scene Token synthetic holdout v1\n\n"
            "Author-created synthetic holdout generated only after the v3 development fixture and evaluator were frozen. "
            "This is not an independently authored or third-party evaluation. Cases vary operation sequences, geometry, thresholds, "
            "utterances and event filters; the six-condition scoring protocol is reused unchanged. Gold answers are stored separately.\n\n"
            "The matrix evaluates information availability with a deterministic structured rule evaluator, not a human or LLM. "
            "Its outputs do not establish general task accuracy. Any change to evaluator/scoring invalidates this holdout as a holdout.\n")
    (OUT/"README.md").write_text(readme,encoding="utf-8")
    print(json.dumps({name:{k:v for k,v in row.items() if k not in ("cases","levels")} for name,row in summary.items()},ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
