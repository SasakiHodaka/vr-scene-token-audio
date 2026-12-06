"""Compare semantic content on the existing Unity Token and receiver."""
from itertools import combinations
import json
from time import perf_counter_ns

from compare_live_judgment import select_fields
from scene_token_contract_composition import representations
from scene_token_judgment import choose, evaluate_payload
from unity_observation_pipeline import Receiver, deliver, encode, key, present, state_roots

CONTENT = ("space", "operation", "work", "speech", "relations")
AXES = (*CONTENT, "history")
CONDITIONS = {"F": "full", "W": "latest", "R": "gap"}
CONTEXT_DIMENSIONS = ("work", "person_id", "role", "skill", "stage")
QUESTIONS = {
    "progress": {"work"},
    "operations": {"operation", "history"},
    "reattach": {"operation", "history"},
    "speech-target": {"speech", "relations"},
    "speech-context": {"speech", "relations", "operation", "work", "history"},
    "join": {"work", "operation", "history"},
    "position": {"space"},
}
COMPOUND = {"reattach": "Q9", "speech-target": "Q11", "speech-context": "Q13"}
STATE_FIELDS = {"object": "space", "actor": "space", "spatial": "space",
                "operation": "operation", "attachment": "work",
                "process": "work", "audio": "speech"}
EVENT_FIELDS = {"operation": "operation", "process": "work", "speech": "speech",
                "relation": "relations"}


def state_field(address):
    domain, _, field = json.loads(address)
    if (domain in ("object", "actor") and field == "rotation") or domain == "xr_hand":
        return "tracking"
    return STATE_FIELDS.get(domain)


def purpose_fields(question, condition):
    coverage = CONDITIONS[condition]
    if question in COMPOUND:
        decision = choose(COMPOUND[question], coverage, "records")
        mapping = {"speech": {"speech"}, "relations": {"relations"}, "history": {"operation", "history"}}
        fields = set().union(*(mapping[name] for name in decision["fields"]))
        if question == "reattach":
            fields.add("operation")
        if question == "speech-context":
            fields.update(("operation", "work"))
        return fields, {"selector": "Q7–Q14", **decision}
    basic = {"progress": "Q1", "operations": "Q4", "join": "Q3"}.get(question)
    if basic:
        sections = select_fields("E4", basic, coverage)
        fields = set().union(*({"work"} if name in ("state", "root") else
                               {"operation", "history"} if name == "events" else {"operation"}
                               for name in sections))
        # Q3 selects a compact count. This join question specifically requires
        # replayable history, so a count alone cannot replace that requirement.
        if question == "join":
            fields.update(("work", "history"))
        if question in {"operations", "join"} and condition != "F":
            fields.discard("history")
        return fields, {"selector": "E4", "sections": sorted(sections),
                        "reason": ("join-requires-current-state-and-replayable-count"
                                   if question == "join" else "request-fields")}
    return {"space"}, {"selector": "position", "reason": "position-requires-space"}


def variants(question, condition, exhaustive=False):
    for count in range(1, len(CONTENT) + 1):
        fields = set(CONTENT[:count])
        if "operation" in fields:
            fields.add("history")
        yield f"C{count}", fields, {"reason": "cumulative-content"}
    fields, decision = purpose_fields(question, condition)
    yield "C6", fields, decision
    for removed in AXES:
        yield f"without-{removed}", set(AXES) - {removed}, {"reason": "single-removal"}
    if exhaustive:
        for size in range(len(AXES) + 1):
            for fields in combinations(AXES, size):
                yield "mask-" + ("-".join(fields) or "empty"), set(fields), {"reason": "subset"}


def project(delivery, fields):
    frames = []
    for frame in delivery["tokens"]:
        source = frame["snapshot"]
        final = frame["index"] == delivery["delivery"]["at_s"]
        states = {k: v for k, v in source["state_end"].items()
                  if final and state_field(k) in fields}
        relations = source["relations"] if final and "relations" in fields else {}
        roots = {eid for cell in states.values() for eid in state_roots(cell)}
        roots.update(r["evidence_id"] for r in relations.values())
        events = [e for e in frame["events"] if EVENT_FIELDS.get(e["kind"]) in fields
                  and ("history" in fields or (final and e["kind"] == "speech"))]
        snapshot = {**source, "state_end": states, "relations": relations,
                    "process_states": source["process_states"] if final and "work" in fields else {},
                    "evidence": {eid: source["evidence"][eid] for eid in roots}}
        frames.append({**frame, "events": events, "snapshot": snapshot})
    return {**delivery, "tokens": frames}


def judgment(receiver, request, fields):
    question = request["question"]

    def result(value=None, reason=None, ids=()):
        records = {eid: receiver.evidence[eid] for eid in ids if eid in receiver.evidence}
        if not reason and set(ids) != records.keys():
            reason = "root-record-missing"
        return {"status": "hold" if reason else "known", "value": None if reason else value,
                "reason": reason or None, "evidence_ids": sorted(set(ids)), "records": records}

    if not receiver.ready:
        return result(reason="source-observation-gap")
    needed = QUESTIONS[question]
    if "history" in needed and not receiver.complete and needed - {"history"} <= fields:
        return result(reason="whole-recorded-history-unavailable")
    if needed - fields:
        return result(reason="missing-content:" + ",".join(sorted(needed - fields)))
    if question == "reattach":
        answer = receiver.query({"kind": "reattachments", "object": request.get("part")})
        return result({"observed_reattachments": answer["value"]}, answer["reason"], answer["evidence_ids"])
    if question in COMPOUND:
        decision = choose(COMPOUND[question], "full" if receiver.complete else "latest", "records")
        answer = evaluate_payload({"token": receiver.packet, "selection": decision}, request)
        if question == "speech-context" and answer["status"] == "known" and not isinstance(answer["value"], dict):
            return result(reason="process-at-speech-unobserved", ids=answer["evidence_ids"])
        if question == "speech-context" and answer["status"] == "known" and answer["value"]["process_at_speech"] is None:
            return result(reason="process-at-speech-unknown", ids=answer["evidence_ids"])
        return result(answer["value"], answer["reason"], answer["evidence_ids"])
    if question == "position":
        queried = receiver.query({"kind": "state", "domain": "object",
                                  "entity": request["part"], "field": "position"})
        return result(queried["value"], queried["reason"], queried["evidence_ids"])
    if question in {"operations", "join"}:
        operations = [e for f in receiver.tokens for e in f["events"] if e["kind"] == "operation"
                      and (not request.get("part") or e["object_id"] == request["part"])]
        if question == "operations":
            return result([{k: e.get(k) for k in ("action", "object_id", "target_id", "observed_at_s")}
                           for e in operations], ids=[e["event_id"] for e in operations])
    phase = receiver.query({"kind": "state", "domain": "process", "entity": request["task"], "field": "state"})
    if phase["status"] != "known" or question == "progress":
        return result(phase["value"], phase["reason"], phase["evidence_ids"])
    connection = receiver.query({"kind": "state", "domain": "attachment",
                                 "entity": request["part"], "field": "connection"})
    ids = phase["evidence_ids"] + connection["evidence_ids"]
    if connection["status"] != "known":
        return result(reason=connection["reason"], ids=ids)
    attached = [e for e in operations if e["action"] == "attach"]
    return result({"process": phase["value"], "connection": connection["value"],
                   "observed_attach_count": len(attached)}, ids=ids + [e["event_id"] for e in attached])


def summarize(rows):
    groups = {}
    for row in rows:
        scope = (row["condition"], row["composition"])
        summary = groups.setdefault(scope, {
            "condition": scope[0], "composition": scope[1], "cases": 0,
            "known": 0, "hold": 0, "scores": {}, "false_assertions": 0,
            "bytes": 0, "processing_ns": 0,
            "required_roots": 0, "retained_roots": 0,
        })
        summary["cases"] += 1
        summary[row["answer"]["status"]] += 1
        summary["bytes"] += row["bytes"]
        summary["processing_ns"] += row["processing_ns"]
        score = row["score"] or "unscored"
        summary["scores"][score] = summary["scores"].get(score, 0) + 1
        summary["false_assertions"] += row["false_assertion"] is True
        retention = row["required_root_retention"]
        if retention is not None:
            summary["required_roots"] += retention["required"]
            summary["retained_roots"] += retention["retained"]
    for summary in groups.values():
        required = summary["required_roots"]
        summary["required_root_retention"] = summary["retained_roots"] / required if required else None
        if summary["scores"].get("unscored") == summary["cases"]:
            summary["false_assertions"] = None
    return list(groups.values())


def summarize_context(rows):
    groups = {}
    for row in rows:
        for dimension in CONTEXT_DIMENSIONS:
            value = row["context"].get(dimension)
            if isinstance(value, str) and value.strip():
                groups.setdefault((dimension, value), []).append(row)
    return [{"dimension": dimension, "value": value, "summary": summarize(group)}
            for (dimension, value), group in sorted(groups.items())]


def compare(packet, design):
    rows, relation_alternatives, seen = [], [], set()
    if design.get("session_id") != packet["metadata"]["session_id"]:
        raise ValueError("Composition request session does not match capture")
    if not design.get("cases"):
        raise ValueError("At least one composition request is required")
    if any("expected" in case for case in design["cases"]) and not present(design.get("provenance")):
        raise ValueError("Scored comparisons require an annotation source")
    for case in design["cases"]:
        request = case["request"]
        question, at = request["question"], case["at"]
        if case["id"] in seen or question not in QUESTIONS:
            raise ValueError("Duplicate case ID or unsupported composition question")
        seen.add(case["id"])
        required = {"progress": ("task",), "join": ("task", "part"), "position": ("part",),
                    "speech-target": ("utterance",), "speech-context": ("utterance",)}
        if any(not present(request.get(k)) for k in required.get(question, ())):
            raise ValueError(f"Missing request ID for {case['id']}")
        if not isinstance(case.get("context", {}), dict):
            raise ValueError("Context must be a JSON object")
        for condition in CONDITIONS:
            delivery = deliver(packet, condition, at)
            if delivery is None:
                continue
            cache = {}
            for name, fields, selection in variants(question, condition, design.get("exhaustive", False)):
                mask = frozenset(fields)
                if mask not in cache:
                    started = perf_counter_ns()
                    wire = encode(project(delivery, fields))
                    receiver = Receiver(wire)
                    answer = judgment(receiver, request, fields)
                    cache[mask] = len(wire), answer, receiver.evidence.keys(), perf_counter_ns() - started
                    if name == "C5" and question == "speech-target":
                        candidates, rejected = representations(receiver, {
                            "purpose": "speech-target", "subject": request["utterance"],
                            "precision": "part", "proof": "root",
                        })
                        relation_alternatives.append({"case": case["id"], "at": at, "condition": condition,
                            "utterance": request["utterance"], "candidates": candidates, "rejected": rejected,
                            "speech_target_status": answer["status"], "speech_target_reason": answer["reason"],
                            "equivalent": answer["status"] == "known" and len(candidates) == 2
                            and all(item["value"] == answer["value"] for item in candidates.values())})
                size, answer, available_roots, processing_ns = cache[mask]
                expected = case.get("expected", {}).get(condition, case.get("expected", {}).get("all"))
                score = None
                retention = None
                false_assertion = None
                if expected is not None:
                    required_roots = set(expected.get("roots", ()))
                    if required_roots:
                        retention = {"required": len(required_roots),
                                     "retained": len(required_roots & available_roots)}
                    if answer["status"] == "hold":
                        score = "unexpected-hold" if "value" in expected else "expected-hold"
                        false_assertion = False
                    else:
                        false_assertion = "value" not in expected or answer["value"] != expected["value"]
                        score = ("correct" if not false_assertion
                                 and required_roots <= set(answer["evidence_ids"]) else "wrong")
                rows.append({"case": case["id"], "at": at, "condition": condition, "composition": name,
                             "lost": delivery["delivery"]["lost"], "request": request,
                             "context": case.get("context", {}), "fields": sorted(fields),
                             "selection": selection, "bytes": size, "processing_ns": processing_ns,
                             "required_root_retention": retention, "answer": answer, "score": score,
                             "false_assertion": false_assertion})
    return {"session_id": design["session_id"], "provenance": design.get("provenance"),
            "execution_mode": packet["metadata"]["execution_mode"], "rows": rows,
            "summary": summarize(rows), "context_summary": summarize_context(rows),
            "speech_relation_alternatives": relation_alternatives}
