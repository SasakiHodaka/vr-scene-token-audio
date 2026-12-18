"""Expert-approved coaching built on the live Scene Token receiver."""
from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4

from scene_token_support_dialogue import context
from unity_observation_pipeline import encode, load_json

CANDIDATES = {
    "clarify": "どの部品、どの工程について質問していますか？",
    "prompt": "取り付ける前に、どんなことを確かめるとよいでしょうか？",
    "hint": "この工程で使う取付先の形を、部品と見比べてみてください。",
    "direct": "強調表示された取付先を確認してください。",
}


def snapshot(row, base, history, session, worker, at, sequence, handled):
    dialogue = row.get("dialogue", {})
    observed = dialogue.get("context") or context(row["token"])
    expected_task = base.get("task")
    target_uncertain = observed["status"] == "ready" and (
        (base.get("part") is not None and observed.get("part_id") != base.get("part"))
        or (expected_task is not None and observed.get("process_id") != expected_task)
        or not observed.get("part_id") or not observed.get("process_id"))
    available = (list(CANDIDATES) if base["status"] == "guide" and not target_uncertain
                 else ["clarify", "prompt"])
    skill = row.get("skill_assessment") or {}
    preferred = {"novice": "hint", "experienced": "prompt"}.get(skill.get("level"))
    recommendation = row.get("learned_policy", {}).get("recommendation", {})
    learned = recommendation.get("action")
    if recommendation.get("support_needed") != "no" and learned in available:
        preferred = learned
    if base["status"] == "guide" and not target_uncertain and preferred in available:
        available.remove(preferred)
        available.insert(0, preferred)
    choices = [{"kind": name, "text": CANDIDATES[name]} for name in available]
    proposal = dialogue.get("selection", {})
    if recommendation.get("support_needed") == "no":
        proposal = {"action": "hold", "provider_status": "learned-policy"}
    elif learned in available and not target_uncertain:
        proposal = {"action": learned, "provider_status": "learned-policy"}
    question = observed.get("utterance_id")
    last_work = next((e for e in reversed(history) if e["kind"] in ("operation", "process")), {})
    revision = sha256(encode([session, worker, question, observed.get("transcript_revision"),
                              observed.get("confirmation", {}).get("reply_id"),
                              observed.get("part_id"),
                              observed.get("process_id"), base.get("phase"), base.get("target"),
                              base["status"], base["reason"], last_work.get("action"),
                              last_work.get("object_id"), choices])).hexdigest()
    return {
        "session_id": session, "worker_id": worker, "version": {"at_s": at, "sequence": sequence},
        "revision": revision, "created_utc": datetime.now(timezone.utc).isoformat(), "handled": handled,
        "observed": {"task_label": base.get("task_label", base.get("task", "Unknown task")),
                     "phase": base.get("phase", "unconfirmed"), "part_label": base.get("part_label"),
                     "reason": base.get("reason", "unknown"), "evidence_ids": base.get("evidence_ids", [])},
        "question": observed, "history": history, "skill_assessment": skill or None,
        "confirmation_scope": ({"part": base["part"], "phase": base["task"]}
                               if base.get("part") and base.get("phase") == "started" else {}),
        "navigation": {k: base[k] for k in ("part", "target", "part_position", "target_position", "evidence_ids")
                       if k in base and "direct" in available},
        "candidates": choices, "model_suggestion": {"action": proposal.get("action"),
                      "status": proposal.get("provider_status"), "source": (
                          "learned-policy" if proposal.get("provider_status") == "learned-policy"
                          else dialogue.get("model_source"))},
    }


def active_view(log):
    folder = log.parent
    worker = (folder / "support-worker.active").read_text(encoding="ascii")
    view = load_json((folder / "coach-preview.json").read_bytes())
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(view["created_utc"])).total_seconds()
    if worker != view["worker_id"] or not 0 <= age <= 3:
        raise ValueError("Live coaching session unavailable")
    try:
        result = load_json((folder / "coach-confirmation-result.json").read_bytes())
        if result["session_id"] == view["session_id"] and result["worker_id"] == worker:
            view["confirmation_result"] = result
    except (OSError, ValueError, KeyError):
        pass
    acknowledged = folder / "support-presentations.jsonl"
    if view["handled"] and acknowledged.exists():
        with acknowledged.open("rb") as stream:
            stream.seek(max(0, acknowledged.stat().st_size - 32768))
            if stream.tell():
                stream.readline()
            for line in stream:
                if not line.endswith(b"\n"):
                    break
                event = load_json(line)
                if event["support_id"] == view["handled"] and event["session_id"] == view["session_id"]:
                    view["learner_display"] = event
                    if event["event_type"] == "presented":
                        view.setdefault("display_started_at_s", event["unity_displayed_at_s"])
        if "display_started_at_s" in view:
            view["after_display"] = [e for e in view["history"]
                                      if e["observed_at_s"] > view["display_started_at_s"]]
    return view


def approve(view, request):
    if request["session_id"] != view["session_id"] or request["revision"] != view["revision"]:
        raise ValueError("Current coaching situation changed")
    kind = request["kind"]
    value = request["text"]
    if not isinstance(value, str) or not 0 < len(value.strip()) <= 400:
        raise ValueError("Enter 1–400 characters")
    if kind not in {option["kind"] for option in view["candidates"]}:
        raise ValueError("Selected candidate is unavailable")
    return {"id": uuid4().hex, "worker_id": view["worker_id"], "session_id": view["session_id"],
            "revision": view["revision"], "kind": kind, "text": value.strip(),
            "approval_origin": "human", "expert_view_version": view["version"]}


def confirm_target(view, request):
    if request["session_id"] != view["session_id"] or request["revision"] != view["revision"]:
        raise ValueError("Current coaching situation changed")
    question, reply = (request[k] for k in ("question_id", "reply_id"))
    texts = {e["utterance_id"]: e for e in view["history"] if e.get("transcript")}
    first, second = texts.get(question), texts.get(reply)
    scope = view["confirmation_scope"]
    if (not scope or not first or not second or not first.get("actor_id")
        or first["actor_id"] != second["actor_id"] or first["observed_at_s"] >= second["observed_at_s"]):
        raise ValueError("Select two ordered transcripts from the same speaker")
    return {"id": uuid4().hex, "worker_id": view["worker_id"], "session_id": view["session_id"],
            "revision": view["revision"],
            "created_utc": datetime.now(timezone.utc).isoformat(), "actor_id": first["actor_id"],
            "question_id": question, "reply_id": reply, **scope}


def auto_reply(view, waiting, config):
    """Accept only an explicit, exact answer in the confirmed work scope."""
    import unicodedata
    if not waiting or not view["confirmation_scope"]:
        return None
    question, actor, asked_at = waiting
    if not 0 <= view["version"]["at_s"] - asked_at <= 25:
        return None
    if view["confirmation_scope"] != {"part": config["part"], "phase": config["task"]}:
        return None

    def normalized(value):
        return "".join(ch for ch in unicodedata.normalize("NFKC", value).casefold()
                       if not ch.isspace() and unicodedata.category(ch)[0] != "P")

    labels = {normalized(label) for label in [config["part_label"], *config.get("part_aliases", [])]
              if isinstance(label, str) and label.strip()}
    replies = {label + suffix for label in labels if label for suffix in ("", "です", "ですよろしくお願いします", "を指しています")}
    original = next((item for item in view["history"] if item.get("utterance_id") == question
                     and item.get("transcript")), None)
    if not original:
        return None
    reply = next((item for item in reversed(view["history"]) if item.get("transcript")
                  and item.get("utterance_id") != question
                  and item["observed_at_s"] >= asked_at), None)
    if not reply or reply.get("actor_id") != actor or normalized(reply["transcript"]) not in replies:
        return None
    return confirm_target(view, {"session_id": view["session_id"], "revision": view["revision"],
                                 "question_id": question, "reply_id": reply["utterance_id"]})


def authorized(command, view):
    return (isinstance(command, dict) and command.get("session_id") == view["session_id"]
            and command.get("worker_id") == view["worker_id"] and command.get("revision") == view["revision"]
            and command.get("kind") in {item["kind"] for item in view["candidates"]}
            and isinstance(command.get("text"), str) and 0 < len(command["text"].strip()) <= 400
            and isinstance(command.get("id"), str) and bool(command["id"]))


def presentation(command, base):
    origin = command.get("approval_origin", "human")
    result = {**base, "approval_origin": origin,
              "reason": {"solo-simulated": "simulated-coaching", "solo-auto-rule": "automatic-rule-coaching",
                         "solo-auto-llm": "automatic-model-coaching"}.get(origin, "expert-approved-coaching"),
              "dialogue_action": command["kind"],
              "dialogue_text": command["text"]}
    if command["kind"] != "direct":
        result["status"] = "hold"
        for key in ("part_position", "target_position", "target", "target_label", "has_positions"):
            result.pop(key, None)
    return result


def render():
    return r"""<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>熟練者向け指導支援</title>
<style>
body{margin:0;background:#edf3f1;color:#16322e;font:16px system-ui,sans-serif}
main{max-width:1150px;margin:auto;padding:32px 18px}
header{margin-bottom:22px}h1{font-size:clamp(26px,4vw,40px);margin:0}
h2{font-size:18px;margin-top:0}.grid{display:grid;grid-template-columns:1.3fr 1fr;gap:16px}
section{background:white;padding:22px;border:1px solid #cfdfd9;border-radius:12px}
label,summary{display:block;font-weight:600;margin:12px 0} summary{cursor:pointer}
select,textarea,button{font:inherit}textarea,select{width:100%;padding:8px;box-sizing:border-box}
button{padding:9px 14px;background:#165f53;color:white;border:0;border-radius:5px;margin-right:8px}
button:disabled{opacity:.55}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:390px;overflow:auto}
@media(max-width:680px){.grid{grid-template-columns:1fr}}
</style><main><header><h1>熟練者向け指導支援</h1><p id="live" role="status">収録に接続中</p></header>
<div class="grid">
<section><h2>初心者の状況</h2><label for="purpose">確認する情報</label>
<select id="purpose"><option value="overview">現在の工程と動作</option>
<option value="question">発話と対象</option><option value="history">直近の操作と工程変化</option>
<option value="navigation">部品と取付先</option><option value="feedback">指導後の操作と工程</option>
<option value="skill">習熟度の設定</option></select>
<pre id="facts"></pre><details><summary>観測記録と根拠ID</summary><pre id="evidence"></pre></details>
<details><summary>回答を聞いて対象を確定</summary>
<form id="confirm-form"><p id="scope"></p><label for="original">元の質問</label><select id="original"></select>
<label for="reply">回答</label><select id="reply"></select>
<button id="confirm" disabled>画面の部品・工程で確定</button><p id="confirm-result" role="status"></p></form></details></section>
<section><h2>指導を選んで送信</h2><p id="suggestion"></p>
<form id="form"><label for="kind">指導候補</label><select id="kind"></select>
<label for="text">初心者に伝える文</label><textarea id="text" rows="5" maxlength="400" required></textarea>
<button id="send" disabled>初心者へ送信</button><button id="copy" type="button">コピー</button>
</form><p id="result" role="status"></p></section></div></main>
<script>
const el=id=>document.getElementById(id);
const labels={clarify:"確認質問",prompt:"思考を促す質問",hint:"具体的なヒント",direct:"直接案内",hold:"保留",status:"状況提示"};
const skillLabels={novice:"初心者",experienced:"経験者",unknown:"未判定"};
let view=null, pending=null, ready=false;
let confirmationPending=null;
const requestHeaders={"Content-Type":"application/json","X-Scene-Token-Coach":"1"};
function showFacts(){
  if(!view){el("facts").textContent="更新待ち";return;}
  const selection=el("purpose").value;
  const v=view.observed, q=view.question, nav=view.navigation;
  const history=rows=>rows.map(r=>r.observed_at_s.toFixed(2)+" 秒  "+(r.transcript||r.action||r.process_state||"工程")+
    "  "+(r.object_id||r.process_id||r.utterance_id||"")).join("\n")||"観測待ち";
  const skill=view.skill_assessment;
  const data={overview:v,question:q,history:view.history,navigation:nav,feedback:view.after_display||[],skill}[selection];
  el("facts").textContent={
    overview:[v.task_label,"工程状態 "+(v.phase||"未確定"),"部品 "+(v.part_label||"未確定"),
      "直近の作業記録 "+(view.history.at(-1)?.action||view.history.at(-1)?.process_state||"未取得")].join("\n"),
    question:q.status==="ready"?["発話  "+q.speech.text,"確認回答  "+(q.confirmation?.reply.text||"未取得"),
      "対象  "+(q.part_id||"未確定"),"対象候補  "+(q.part_candidates?.map(item=>item.id).join("、")||q.part_candidate?.id||"未取得"),
      ...(q.overlapping_utterances?.length?["重なった発話  "+q.overlapping_utterances.map(item=>item.actor_id).join("、")]:[]),
      "発話目的の推定  "+q.intent_candidate].join("\n"):"発話の取り込み待ち",
    history:history(view.history),navigation:nav.target?"部品 "+nav.part+"\n取付先 "+nav.target:"取付先案内の根拠が揃っていません",
    feedback:history(view.after_display||[]),
    skill:skill?"設定 "+skillLabels[skill.level]+"\n根拠 "+skill.basis:"習熟度は未設定です"
  }[selection];
  el("evidence").textContent=JSON.stringify(data,null,2);
}
async function update(){
  try{
    const response=await fetch("/coach/status",{cache:"no-store"});
    if(!response.ok) throw Error();
    const next=await response.json();
    const changed=!view||view.revision!==next.revision;
    view=next;
    const texts=[...new Map(view.history.filter(row=>row.transcript).map(row=>[row.utterance_id,row])).values()];
    for(const id of ["original","reply"]){
      const previous=el(id).value;
      el(id).replaceChildren(...texts.map(row=>new Option(row.utterance_id+" ／ "+row.transcript,row.utterance_id)));
      if(texts.some(row=>row.utterance_id===previous))el(id).value=previous;
      else if(id==="reply")el(id).selectedIndex=texts.length-1;
    }
    const scope=view.confirmation_scope;
    el("scope").textContent=scope?.part?"確認する部品 "+scope.part+" ／ 工程 "+scope.phase:"確定できる作業範囲を待っています。";
    if(confirmationPending&&view.confirmation_result?.id===confirmationPending){
      confirmationPending=null;
      el("confirm-result").textContent=view.confirmation_result.accepted
         ?"対象確定をUnityの収録に登録しました。":"対象確定を拒否しました。質問・回答・現在の工程を確認してください。";
    }
    if(changed){
      el("kind").replaceChildren(...view.candidates.map(c=>new Option(labels[c.kind],c.kind)));
      el("text").value=view.candidates[0]?.text||"";
      el("result").textContent="状況が変わりました。内容を確認してください。";
    }
    if(pending&&next.handled===pending){
      el("result").textContent="指導を支援ワーカーに渡しました。";
      pending=null;
    }else if(pending&&changed){
      el("result").textContent="作業状況が変わり、指導は適用されませんでした。";
      pending=null;
    }
    const s=view.model_suggestion;
    el("suggestion").textContent=s.action?"候補 "+(labels[s.action]||s.action)+" ／ 出典 "+(s.source||s.status):"判断候補の更新待ち";
    if(view.read_only) el("result").textContent="一人・全自動（閲覧専用） "+(view.automatic?.active?.text||"判断・応答待ち");
    const display=view.learner_display;
    el("live").textContent="観測境界 "+view.version.at_s+" 秒"
      +(display?" ／ 初心者側 "+(display.event_type==="presented"?"表示を記録":"消去を記録"):"");
    ready=true;
    showFacts();
  }catch{
    ready=false;
    el("live").textContent="更新待ち。送信は一時停止しています。";
  }finally{
    el("send").disabled=!ready||view?.read_only||!!pending||!view?.candidates.length;
    el("confirm").disabled=!ready||view?.read_only||!!confirmationPending||!view?.confirmation_scope?.part||el("reply").options.length<2;
    setTimeout(update,ready && view?.event_driven ? 250 : 900);
  }
}
el("purpose").onchange=showFacts;
el("kind").onchange=()=>{el("text").value=view.candidates.find(x=>x.kind===el("kind").value)?.text||"";};
el("copy").onclick=async()=>{
  try{await navigator.clipboard.writeText(el("text").value);el("result").textContent="コピーしました。";}
  catch{el("text").select();el("result").textContent="選択した文をコピーしてください。";}
};
el("form").onsubmit=async e=>{
  e.preventDefault();
  if(!view||!ready||pending)return;
  el("send").disabled=true;
  try{
    const response=await fetch("/coach/approve",{method:"POST",headers:requestHeaders,
      body:JSON.stringify({session_id:view.session_id,revision:view.revision,kind:el("kind").value,text:el("text").value})});
    if(!response.ok)throw Error();
    pending=(await response.json()).id;
    el("result").textContent="作業側での処理を待っています。";
  }catch{el("result").textContent="送信できませんでした。現在の状況を確認してください。";}
};
el("confirm-form").onsubmit=async e=>{
  e.preventDefault();
  if(!view||!ready||confirmationPending)return;
  confirmationPending=true;
  el("confirm").disabled=true;
  try{
    const response=await fetch("/coach/confirm",{method:"POST",headers:requestHeaders,
      body:JSON.stringify({session_id:view.session_id,revision:view.revision,
         question_id:el("original").value,reply_id:el("reply").value})});
    if(!response.ok)throw Error();
    confirmationPending=(await response.json()).id;
    el("confirm-result").textContent="Unityの取り込みを待っています。";
  }catch{
    confirmationPending=null;
    el("confirm-result").textContent="質問・回答の順序と現在の工程を確認してください。";
  }
};
update();
</script></html>"""
