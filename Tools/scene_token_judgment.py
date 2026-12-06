"""Request-driven projection and receiver-side judgments for Q7–Q14."""
from time import perf_counter_ns

from unity_observation_pipeline import Receiver, STATE_REASONS, encode, key, observation_status, present, reduce, speech_part, state_roots
from relation_scene_token import select

NEEDS = {
    "Q7": {"attachment"}, "Q8": {"attachment"}, "Q9": {"history"},
    "Q10": {"attachment"}, "Q11": {"speech", "relations"},
    "Q12": {"speech", "relations"}, "Q13": {"speech", "relations", "history"},
    "Q14": {"speech", "relations", "history"},
}
ALL = set().union(*NEEDS.values())


def choose(question, coverage, evidence, mode="purpose"):
    if question not in NEEDS or coverage not in {"full", "latest", "gap"} or evidence not in {"records", "ids"}:
        raise ValueError("Unsupported judgment request")
    if mode not in {"state", "events", "fixed", "dynamic", "purpose"}:
        raise ValueError("Unsupported representation")
    needed = NEEDS[question]
    if mode == "state":
        fields = {"attachment"}
    elif mode == "events":
        fields = {"history"}
    elif mode == "fixed":
        fields = ALL
    else:
        fields = needed
        if mode == "purpose" and question in {"Q9", "Q13", "Q14"} and coverage != "full":
            fields = needed - {"history"}
    return {"fields": sorted(fields), "evidence": evidence,
            "reason": ("complete-history-required" if mode == "purpose" and fields != needed else
                       "fixed-baseline" if mode in {"state", "events", "fixed"} else "request-fields"),
            "coverage": coverage, "question": question}


def project(receiver, decision):
    """Project only evidence and snapshots already available at this receiver."""
    fields = set(decision["fields"])
    frames = []
    for received in receiver.tokens:
        snap = received["snapshot"].copy()
        frame = {**received, "snapshot": snap}
        snap["state_end"] = {k: v for k, v in snap["state_end"].items()
                             if ("attachment" in fields and k.startswith('["attachment",'))
                             or ("speech" in fields and k.startswith('["audio",'))}
        if "relations" not in fields:
            snap["relations"] = {}
        snap["process_states"] = {}
        ids = {eid for v in snap["state_end"].values() for eid in state_roots(v)}
        ids.update(r["evidence_id"] for r in snap["relations"].values())
        snap["evidence"] = {k: v for k, v in snap["evidence"].items() if k in ids}
        if "history" not in fields:
            frame["events"] = []
        else:
            frame["events"] = [e for e in frame["events"] if e["kind"] in ("operation", "speech", "process")
                               or (e["kind"]=="native" and e.get("action")=="attachment_snapshot")]
        frames.append(frame)
    packet = {**receiver.packet, "tokens": frames}
    return {"token": packet, "selection": decision}


def evaluate_payload(payload, request):
    receiver = Receiver(encode(payload["token"]))
    decision = payload["selection"]
    q = decision["question"]
    fields = set(decision["fields"])
    catalog = request.get("catalog") or {}
    parts = catalog.get("parts") or {}
    scope = request.get("part")
    utterance = request.get("utterance")
    def result(status, value=None, reason=None, ids=()):
        roots = sorted(set(ids))
        missing = [i for i in roots if i not in receiver.evidence]
        if status == "known" and missing and decision["evidence"] == "records":
            status, value, reason = "hold", None, "root-record-missing"
        return {"status": status, "value": value, "reason": reason, "evidence_ids": roots,
                "missing_evidence_ids": missing,
                "records": {i: receiver.evidence[i] for i in roots if i in receiver.evidence}
                if decision["evidence"] == "records" else {}}

    if not receiver.ready:
        return result("hold", reason="source-observation-gap")
    if not NEEDS[q] <= fields:
        # Complete raw operation logs can derive attachment state when a baseline exists.
        if q not in {"Q7", "Q8", "Q10"} or not receiver.complete or "history" not in fields:
            return result("hold", reason="complete-history-required" if decision["reason"]=="complete-history-required"
                          else "required-fields-omitted")
    if q in {"Q7", "Q8", "Q10"}:
        objects = [scope] if q == "Q8" else sorted(parts)
        if not objects or any(not present(p) for p in objects):
            return result("hold", reason="part-scope-missing")
        if "attachment" not in fields:
            state = {"state_end": {}}
            for f in receiver.tokens:
                for event in f["events"]:
                    if event["kind"] in ("operation", "native"):
                        reduce(state, event, receiver.meta)
            cells = state["state_end"]
        else:
            cells = receiver.snapshot["state_end"]
        known, unresolved, ids = {}, set(), []
        for obj in objects:
            cell = cells.get(key("attachment", obj, "connection"))
            ids.extend(state_roots(cell))
            status = observation_status(cell)
            if status != "known":
                unresolved.add(status)
                continue
            value = cell["value"].copy()
            expected = parts.get(obj, {}).get("target_id")
            value["correct_target"] = (value["target_id"] == expected
                                       if value["attached"] and present(expected) and present(value["target_id"]) else None)
            known[obj] = value
        if unresolved:
            condition = next(s for s in ("conflict", "unobserved", "unknown", "not_applicable") if s in unresolved)
            return result("hold", reason=STATE_REASONS[condition], ids=ids)
        if q == "Q10" and not catalog.get("complete"):
            return result("hold", reason="part-state-or-catalog-incomplete", ids=ids)
        if q == "Q8" and known[scope]["attached"] and not present(known[scope]["target_id"]):
            return result("hold", reason="attachment-target-unobserved", ids=ids)
        value = (known[scope] if q == "Q8" else
                 [p for p in known if known[p]["attached"] == (q == "Q7")])
        return result("known", value, ids=ids)

    if q == "Q9":
        answer = receiver.query({"kind": "reattachments"})
        return result("known" if answer["status"] == "known" else "hold",
                      answer["value"], answer["reason"], answer["evidence_ids"])

    markers = [e for e in receiver.evidence.values()
               if e.get("kind") == "speech" and e.get("action") == "start" and e.get("utterance_id") == utterance]
    if len(markers) != 1 or not present(markers[0].get("actor_id")):
        return result("hold", reason="unique-speech-start-required")
    marker = markers[0]
    ids = [marker["event_id"]]
    phase = select(receiver.snapshot, "refers_to", utterance, receiver.at)
    part = speech_part(receiver.snapshot, utterance, receiver.at)
    target = phase if q == "Q12" else part
    ids.extend(target["evidence_ids"])
    if target["status"] != "known":
        return result("hold", reason=target["status"] + "-speech-relation", ids=ids)
    if q in {"Q11", "Q12"}:
        return result("known", target["value"], ids=ids)

    if not receiver.complete:
        return result("hold", reason="operation-history-incomplete", ids=ids)
    # A later relation declaration can describe an utterance, but cannot prove
    # the association was already known at the time of speech.
    if any(receiver.evidence.get(i, {}).get("sequence", float("inf")) > marker["sequence"]
           for i in target["evidence_ids"]):
        return result("hold", reason="target-not-established-at-speech", ids=ids)
    actor = marker["actor_id"] if q == "Q13" else request.get("actor")
    if not present(actor):
        return result("hold", reason="operation-actor-unspecified", ids=ids)
    if q == "Q14" and request.get("instruction_event") != marker["event_id"]:
        return result("hold", reason="instruction-not-independently-designated", ids=ids)
    operations = [e for f in receiver.tokens for e in f["events"]
                  if e["kind"] == "operation" and e["object_id"] == part["value"]
                  and ((e["sequence"] < marker["sequence"]) if q == "Q13" else
                       (e["sequence"] > marker["sequence"]))]
    if q == "Q13":
        operations = operations[-1:]
    verified = [e for e in operations if e.get("actor_id") == actor]
    if not verified:
        return result("hold", reason="actor-linked-operation-unobserved", ids=ids)
    ids.extend(e["event_id"] for e in verified)
    value = [{"event_id": e["event_id"], "action": e["action"], "at_s": e["observed_at_s"]}
             for e in verified]
    phase_attributed_at_speech = (phase["status"] == "known"
                                 and all(receiver.evidence.get(i, {}).get("sequence", float("inf")) <= marker["sequence"]
                                         for i in phase["evidence_ids"]))
    if q == "Q13" and phase_attributed_at_speech:
        earlier = [e for f in receiver.tokens for e in f["events"] if e["kind"] == "process"
                   and e["process_id"] == phase["value"] and e["sequence"] < marker["sequence"]]
        if earlier:
            ids.extend(phase["evidence_ids"])
            ids.append(earlier[-1]["event_id"])
            value = {"operations": value, "process_at_speech": earlier[-1]["process_state"] if earlier[-1]["known"] else None}
    return result("known", value, ids=ids)


def execute(receiver, request):
    start = perf_counter_ns()
    selection = choose(request["q"], request["coverage"], request.get("evidence", "records"),
                       request.get("mode", "purpose"))
    selection_ns = perf_counter_ns() - start
    payload = project(receiver, selection)
    return payload, evaluate_payload(payload, request), selection_ns
