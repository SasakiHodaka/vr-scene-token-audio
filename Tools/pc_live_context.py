"""Task-specific views over the same observations used by the PC coach."""
import json
import math
from forecast_pilot import online
from pc_guidance import drone_assembly_definition
from run_persona_workbench_simulation import STEPS  # compatibility for existing analysis scripts

PARTS = {"magnetic-leg":"脚", "upper-board":"上板"}


def subject(text):
    """Resolve an explicit name, including a general Japanese correction construction."""
    names = [p for p, label in PARTS.items() if label in text or p in text]
    for correction in ("ではなく", "じゃなくて", "じゃなく", "ではない", "じゃない"):
        if correction not in text:
            continue
        before, after = text.split(correction, 1)
        left = [p for p, label in PARTS.items() if label in before or p in before]
        right = [p for p, label in PARTS.items() if label in after or p in after]
        if len(left) == len(right) == 1 and left[0] != right[0]:
            return right[0]
    # ASR near-misses and unresolved multi-part mentions abstain.
    return names[0] if len(names)==1 else None


def demo_pose(trial):
    q=dict(x=0,y=0,z=0,w=1)
    trial.emit("pose",actor_id="learner",position=dict(x=.5,y=.2,z=-1),has_position=True)
    trial.observations[-1]["source"]="tracked_head"
    at=trial.observations[-1]["observed_at_s"]
    trial.emit("native",action="actor_orientation",actor_id="learner",evidence_note=json.dumps(q))
    for hand,x in (("left",.25),("right",.75)):
        trial.emit("native",action="hand_pose",subject_id=hand,
                   evidence_note=json.dumps(dict(frame="xr_tracking_origin",position=dict(x=x,y=.05,z=-.4),rotation=q)))
        trial.observations[-1]["source"]="demo_identity_origin"
    for r in trial.observations[-3:]:
        r["observed_at_s"]=at


def tracking(rows):
    hands, heads, rotations = {}, {}, {}
    for r in rows:
        if r["kind"]=="gap":
            hands.clear()
            heads.clear()
            rotations.clear()
        action=r.get("action")
        actor=r.get("actor_id")
        if r["kind"]=="pose" and actor and r.get("source")=="tracked_head":
            heads[actor]=r
        if action=="actor_orientation" and actor:
            rotations[actor]=r
        if action=="hand_pose":
            hands[r["subject_id"]]=r
    now=rows[-1]["observed_at_s"]
    def fresh(r):
        return r and r.get("known") is True and 0<=now-r["observed_at_s"]<=.5
    def pose(p,q,ids):
        try:
            xyz=[p[k] for k in "xyz"]
            norm=sum(q[k]**2 for k in "xyzw")
            if all(map(math.isfinite,xyz)) and abs(norm-1)<.01:
                return dict(xyz=xyz,rotation=q,evidence=ids)
        except (KeyError,TypeError,ValueError):
            pass
    result={}
    for hand,r in hands.items():
        if fresh(r):
            data=json.loads(r["evidence_note"])
            # XR tracking space cannot be treated as Unity world without calibration.
            position=data["position"]
            rotation=data["rotation"]
            ids=[r["event_id"]]
            if data.get("frame")=="xr_tracking_origin" and r.get("source")!="demo_identity_origin":
                origin=next((x for x in reversed(rows) if x.get("action")=="xr_origin_world"
                             and x["sequence"]<=r["sequence"]),None)
                if not fresh(origin) or r["coordinate_frame"]!="unity_world":
                    continue
                transform=json.loads(origin["evidence_note"])
                a=transform["rotation"]
                if not pose(transform["position"],a,[]):
                    continue
                def multiply(u,v):
                    x,y,z,w=[u[k] for k in "xyzw"]
                    i,j,k,l=[v[n] for n in "xyzw"]
                    return dict(x=w*i+x*l+y*k-z*j,y=w*j+y*l+z*i-x*k,
                                z=w*k+z*l+x*j-y*i,w=w*l-x*i-y*j-z*k)
                inv={k:(a[k] if k=="w" else -a[k]) for k in "xyzw"}
                offset=multiply(multiply(a,dict(position,w=0)),inv)
                position={k:transform["position"][k]+offset[k] for k in "xyz"}
                rotation=multiply(a,rotation)
                ids.append(origin["event_id"])
            value=pose(position,rotation,ids)
            if value:
                result[hand]=value
    if len(heads)==1:
        actor,r=next(iter(heads.items()))
        rot=rotations.get(actor)
        if fresh(r) and fresh(rot) and r.get("has_position") and abs(r["observed_at_s"]-rot["observed_at_s"])<=.1:
            head=pose(r["position"],json.loads(rot["evidence_note"]),[r["event_id"],rot["event_id"]])
            if head:
                result["head"]=head
    return result


class LiveForecast:
    def __init__(self, definition=None):
        definition = definition or drone_assembly_definition()
        self.stream = online({step.part:step.mount for step in definition.steps})
        self.last = next(self.stream)
        self.anchor = None

    def append(self, rows):
        if self.stream is None:
            return None
        for row in rows:
            try:
                self.last = self.stream.send(row)
            except (KeyError, ValueError):
                self.stream = None
                return None
            if row["kind"] == "operation":
                self.anchor = row
            if row["kind"] == "session_end":
                self.stream = None
                return None
        return render_prediction(self.last, self.anchor)


def prediction(rows):
    return LiveForecast().append(rows)


def render_prediction(last, anchor):
    if not last:
        return None
    predictions=[]
    for key in ("next_action","stall_proxy","unexpected_target"):
        task=last[key]
        value=task.get("online")
        if value is None:
            continue
        support=task.get("support",0)
        majority_share=task.get("majority_share")
        uncertainty=("high" if support<3 or majority_share is None or majority_share<.67
                     else "medium" if majority_share<.85 else "low")
        predictions.append({"kind":key,"value":value,"support_count":support,
                            "majority_share":majority_share,"uncertainty":uncertainty,
                            "basis":task.get("context"),"evidence_ids":[anchor["event_id"]]})
    return {"schema":"scene-token-forecast/1",
            "status":"available" if predictions else "insufficient_history",
            "as_of_sequence":last["sequence"],"source":"forward_only_observed_operation_frequency",
            "delivery":"expert_reference_only","automatic_instruction":False,
            "predictions":predictions}


def question(token):
    for speech,eid,_ in token["speech"].values():
        if eid==token["event"]["event_id"]:
            text=speech["text"]
            f2 = token.get("f2", {})
            speech_context = dict(f2.get("speech_context", {}))
            if "speech_summary" in f2:
                speech_context["summary"] = f2["speech_summary"]
            resolution = resolve_speech_target(text, speech_context, token["at_s"])
            evidence = [eid]
            if resolution:
                evidence.extend(resolution["evidence_ids"])
            return dict(kind="question", text=text, part=resolution["part"] if resolution else None,
                        target_basis=resolution["basis"] if resolution else "unresolved",
                        count="何回" in text and ("つか" in text or "把持" in text),
                        evidence=list(dict.fromkeys(evidence)))


def resolve_speech_target(text, context, at_s, max_rejection_age_s=5.0):
    """Resolve a speech target from explicit names or bounded observed context."""
    explicit = subject(text)
    if explicit:
        return {"part": explicit, "basis": "explicit-utterance-label", "evidence_ids": []}
    current_reference = any(word in text for word in ("これ", "それ", "ここ", "今の", "今作業", "作業中", "現在"))
    strong_current = any(word in text for word in ("今の", "今持って", "今作業", "作業中", "現在"))
    attachment_issue = any(word in text for word in ("入ら", "はまら", "嵌まら", "付かな", "つかな",
                                                      "取り付け", "取付", "ずれて", "固定でき"))
    past_failure = (any(word in text for word in ("さっき", "前に", "前の", "過去"))
                    and any(word in text for word in ("拒否", "失敗")))
    if not current_reference and not past_failure:
        return None

    summary = context.get("summary", {})
    held = context.get("held_parts", summary.get("held_parts", {}))
    if isinstance(held, list):
        held = {item["part"]: item["event_id"] for item in held
                if isinstance(item, dict) and item.get("part") and item.get("event_id")}
    recent = context.get("recent_rejections", summary.get("recent_rejections", []))
    eligible = [event for event in recent if type(event.get("at_s")) in (int, float)
                and 0 <= at_s - event["at_s"] <= max_rejection_age_s
                and event.get("part") in PARTS and event.get("event_id")]
    failure_parts = {event["part"] for event in eligible}

    if past_failure:
        if len(failure_parts) != 1:
            return None
        event = max(eligible, key=lambda item: item["at_s"])
        return {"part": event["part"], "basis": "recent-observed-attachment-rejection",
                "evidence_ids": [event["event_id"]]}

    current_target = summary.get("current_target")
    if current_reference and current_target and current_target.get("part") in PARTS:
        age = at_s - current_target.get("at_s", at_s)
        part = current_target["part"]
        if (0 <= age <= max_rejection_age_s and len(held) <= 1
                and (not held or part in held)
                and (not (attachment_issue and failure_parts) or failure_parts == {part} or strong_current)):
            return {"part": part, "basis": "current-observed-operation",
                    "evidence_ids": [current_target["event_id"]]}

    if not attachment_issue:
        return None

    if len(held) > 1:
        return None
    if len(held) == 1:
        part, evidence_id = next(iter(held.items()))
        if failure_parts and failure_parts != {part} and not strong_current:
            return None
        return {"part": part, "basis": "single-observed-held-part", "evidence_ids": [evidence_id]}
    if len(failure_parts) == 1:
        event = max(eligible, key=lambda item: item["at_s"])
        return {"part": event["part"], "basis": "recent-observed-attachment-rejection",
                "evidence_ids": [event["event_id"]]}
    return None


def rule(fact):
    if fact["kind"]=="question":
        if not fact["part"]:
            return "対象の部品名を教えてください。"
        label=PARTS.get(fact["part"],fact["part"])
        if fact.get("count") and fact.get("grabs") is not None:
            return f"{label}の把持記録は{fact['grabs']}回です。"
        failure=fact.get("related_failure")
        if failure and failure.get("part")==fact["part"]:
            target=failure.get("target_id")
            place=f"{target}への" if target else ""
            return f"{label}の{place}取付拒否を確認しました。位置と向きのどちらを確認しますか？"
        return f"{label}について、確認したい点を教えてください。"
    return "取付先を一緒に確認しましょう。" if fact["kind"]=="rejected" else "手助けが必要ですか？"


def compose(fact):
    result = compose_with_trace(fact)
    return result["text"] if result["accepted"] else None


def compose_with_trace(fact):
    import local_agent_team as team
    if fact.get("count") or not fact.get("part"):
        return {"text": rule(fact), "raw_text": None, "accepted": True, "reason": "rule_fallback"}
    observed_failure = fact.get("related_failure")
    # Ask the model to classify the observed situation, not to produce free-form
    # instructions. Render user-facing Japanese from validated fields below so a
    # malformed or echoed completion can never become an instruction.
    target = fact["part"]
    problem = ("attachment_rejected" if observed_failure and
               observed_failure.get("part") == target else "none")
    fields = {
        "target": {"type": "string", "enum": [target]},
        "problem": {"type": "string", "enum": [problem]},
        "cause": {"type": "string", "enum": ["unknown"]},
        "missing": {"type": "string", "enum": ["position_or_orientation", "none"]},
        "action": {"type": "string", "enum": ["clarify", "abstain"]},
    }
    system = ("Classify only the supplied observations. Return the required JSON fields. "
              "target and problem must match the input. cause must be unknown unless an observed cause is supplied; "
              "none is supplied, so use unknown. If problem is attachment_rejected, missing must be "
              "position_or_orientation and action must be clarify. Do not repeat the utterance. "
              "Do not invent a cause, event, or instruction.")
    result=team.ask(team.REVIEWER,
        system,
        dict(utterance=fact["text"], part=PARTS.get(fact["part"],fact["part"]), attached=fact.get("attached"),
             observed_failure=({"part": observed_failure.get("part"),
                                "target_id": observed_failure.get("target_id"),
                                "event_id": observed_failure.get("event_id")}
                               if observed_failure else None)),
        fields,team.doctor(),fresh=True)
    answer=result["answer"]
    expected_missing = "position_or_orientation" if problem == "attachment_rejected" else "none"
    valid = (answer.get("target") == target and answer.get("problem") == problem
             and answer.get("cause") == "unknown"
             and answer.get("missing") == expected_missing
             and answer.get("action") == ("clarify" if problem == "attachment_rejected" else "abstain"))
    text = None
    if valid and problem == "attachment_rejected":
        label = PARTS.get(target,target)
        target_id = observed_failure.get("target_id")
        place = f"{target_id}への" if target_id else ""
        text = f"{label}の{place}取付拒否を確認しました。位置と向きのどちらを確認しますか？"
    reason = "accepted_structured_analysis" if valid else "structured_analysis_mismatch"
    return {"text": text, "raw_text": answer, "structured": answer, "accepted": valid,
            "reason": reason, "model": result.get("model"),
            "input_tokens": result.get("input_tokens"), "output_tokens": result.get("output_tokens"),
            "seconds": result.get("seconds")}
