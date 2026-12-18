"""Repeatable, developer-authored PC probes. Never used to update live policies."""
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median
from time import perf_counter
import json
import sys
import pc_support_loop as loop
import pc_live_context as context
import scene_token_learning as learning

study=loop.study


def scenario(name,i):
    t=study.Trial(name)
    t.command("grab magnetic-leg")
    for _ in range(i%3):
        t.command("release")
        t.command("grab magnetic-leg")
    if i%2:
        t.command("wait 13")
    if i%4==3:
        t.command("mount board-slot")
    for cmd in ("mount leg-socket","grab upper-board","mount board-slot","end"):
        t.command(cmd)
    return t.observations


def forecast_probe():
    total=Counter()
    leads=[]
    for i in range(12):
        rows=scenario("probe-"+str(i),i)
        trials=study.evaluate(rows, {s.part:s.mount for s in context.STEPS})["trials"]
        for t in trials:
            pred=context.prediction(rows[:t["sequence"]]) or {}
            for task in ("next_action","stall_proxy","unexpected_target"):
                outcome=t[task]
                if "actual" not in outcome:
                    continue
                total[task+"_eligible"]+=1
                if task not in pred:
                    continue
                if pred[task]!=outcome["online"]:
                    raise ValueError("Future data affected prefix prediction")
                total[task+"_answered"]+=1
                total[task+"_correct"]+=int(pred[task]==outcome["actual"])
                total[task+"_matched_baseline"]+=int(outcome["baseline"]==outcome["actual"])
                if task=="next_action" and pred[task]==outcome["actual"]:
                    leads.append(outcome["lead_s"])
                if task!="next_action":
                    total[task+"_false_alarm"]+=int(pred[task] and not outcome["actual"])
                    total[task+"_miss"]+=int(not pred[task] and outcome["actual"])
                    total[task+"_positive_answered"]+=int(outcome["actual"])
    return dict(counts=total,correct_next_action_lead_s=leads)


def fault_probe():
    # An erroneous accepted attachment is distinct from a rejected attempt.
    # The trial terminates at the injected event to avoid claiming a completed phase.
    targets={s.part:s.mount for s in context.STEPS}
    records=[]
    for i in range(12):
        t=study.Trial(f"fault-{i}")
        for cmd in ("grab magnetic-leg","mount leg-socket","grab upper-board"):
            t.command(cmd)
        wrong=i%2==1
        prediction=context.prediction(t.observations) or {}
        t.emit("operation",action="attach",actor_id="learner",object_id="upper-board",
               target_id="leg-socket" if wrong else "board-slot")
        result=study.evaluate(t.observations,targets)["trials"][-2]["unexpected_target"]
        if result["actual"]!=wrong:
            raise ValueError("Incorrect fault label")
        records.append(dict(wrong=wrong,predicted=prediction.get("unexpected_target"),lead_s=result["lead_s"],
                            evidence=t.observations[-1]))
    return records


def synthetic_learning():
    train,test=[],[]
    for i in range(6):
        person="sim-A" if i%2==0 else "sim-B"
        rows=scenario(f"policy-{i}",i)
        packet=study.produce(rows[:7],{})
        row=dict(session_id=rows[0]["session_id"],clock_id=rows[0]["clock_id"],learner_id=person,
                 token=packet,learning_context=learning.context_key(packet,"landing-leg"),
                 personal_learning_context=learning.context_key(packet,"landing-leg",part="magnetic-leg",personal=True),
                 training_annotation={"labels":{"support_needed":"yes" if person=="sim-A" else "no",
                                                "composition":"C6"}})
        (train if i<4 else test).append(row)
    pooled=learning.train(train)
    results={"pooled":learning.evaluate(pooled,test)}
    for row in test:
        user=row["learner_id"]
        policy=learning.train(train,user)
        results[user]=learning.evaluate(policy,[row])
    return results


def comparison():
    result=[]
    for part,label in context.PARTS.items():
        for suffix in ("について教えてください","の向きがわかりません","の位置を確認したいです"):
            fact=dict(kind="question",part=part,text=label+suffix,count=False,attached=None)
            for method,fn in (("rule",context.rule),("llm",context.compose)):
                start=perf_counter()
                draft=fn(fact)
                result.append(dict(method=method,input=fact["text"],draft=draft,
                                   elapsed_ms=1000*(perf_counter()-start),
                                   outcome="hold" if not draft else "target_present" if context.subject(draft)==part else "wrong_target",
                                   asks_position_or_orientation=bool(draft and ("位置" in draft or "向き" in draft))))
    return result


def accounting():
    from e1_parts import compare
    rows=[scenario(f"extra-{i:02}",i) for i in range(12)]
    records=[compare(r)["variants"] for r in rows]
    return [dict(queries=n,always=sum(v["parts"]["bytes"] for v in records),
                 requested=sum(v["fetch" if i<n else "summary_count"]["bytes"] for i,v in enumerate(records)),
                 answers_match=all(v["fetch"]["answers"]==v["parts"]["answers"]==v["history"]["answers"] for v in records))
            for n in (0,1,2,6,12)]


def durations(folder):
    events=[json.loads(x) for x in (folder/"events.jsonl").read_bytes().splitlines()]
    frames=[e for e in events if e["kind"]=="drawn"]
    return dict(initial_ms=frames[0]["elapsed_ms"],steady_count=len(frames)-1,
                steady_median_ms=median(e["elapsed_ms"] for e in frames[1:]),
                steady_max_ms=max(e["elapsed_ms"] for e in frames[1:]),
                median_stages={k:median(e["stages"][k] for e in frames[1:]) for k in frames[0].get("stages",{})})


if __name__=="__main__":
    output=study.ROOT/"SceneTokenLogs"/datetime.now().strftime("context-study-%Y%m%d-%H%M%S-%f")
    output.mkdir()
    print(output,flush=True)
    report=dict(faults=fault_probe(),prediction=forecast_probe(),learning=synthetic_learning(),retention=accounting(),
                timings={Path(d).name:durations(Path(d)) for d in sys.argv[1:]},drafts=comparison())
    (output/"results.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
