"""Run the local composition contract with two receiver policies."""
import argparse
import csv
import hashlib
from pathlib import Path
from time import perf_counter_ns

from compare_scene_selection import pack_frames, synthetic_observation
from scene_token_collaboration import validate
from unity_observation_pipeline import encode, load_json

HOLD = "hold"
TABLE = {
    "locate": ("relative_x", "spoken_target", "target_relation"),
    "recover": ("operation", "process_state"),
    "handoff": ("assignee", "process_state"),
    "support": ("process_state", "recent_independent"),
}
EARLY_TABLE = {**TABLE, "locate": ("relative_x", "target_relation"), "recover": ("operation",)}


def select(request, table=TABLE):
    # The request contains no observations, expected decisions or receiver identity.
    if request["purpose"] not in table or request["deadline"] < 0 or request["reference_budget"] < 0:
        raise ValueError("Unknown purpose or invalid timing")
    fields = table[request["purpose"]]
    if request["purpose"] == "support" and (request["role"] != "novice" or request["phase"] == "start"):
        fields = ("process_state",)
    if (request["root_required"] or request["joining"] or request.get("work") == "precision_inspection"
            or request["deadline"] < request["reference_budget"]):
        return fields, "detail", "complete"
    if request.get("audit_later"):
        return fields, "summary_reference", "demand"
    if request["purpose"] == "locate":
        return fields, "summary", "complete"
    return fields, "reference", "demand"


def side(x):
    return "right" if x > 0 else "left" if x < 0 else "aligned"


def judge(purpose, read, variant, request):
    if purpose == "locate":
        observed = read("relative_x")
        direction = side(observed) if isinstance(observed, (int, float)) else observed
        if variant == "B" and read("spoken_target") != read("target_relation"):
            return "clarify_target"
        return direction
    if purpose == "recover":
        operation = read("operation")
        if variant == "B" and read("process_state") == "completed":
            return "verify"
        return "inspect" if operation == "attach" else "align"
    if purpose == "handoff":
        assignee = read("assignee")
        return "wait" if variant == "B" and read("process_state") != "started" else assignee
    state = read("process_state")
    if state == "completed" or request["role"] != "novice":
        return "watch"
    if request["phase"] == "start":
        return "demonstrate"
    return "watch" if read("recent_independent") else "hint"


def answer(facts, request, variant, accessed=None, receiver=judge):
    def read(name):
        if accessed is not None:
            accessed.add(name)
        return facts[name]

    try:
        return receiver(request["purpose"], read, variant, request)
    except KeyError:
        return HOLD


def project(token, fields, representation):
    validate(token)
    observation = token["events"][0]
    picked = {key: value for key, value in observation["bundle"].items() if key in fields}
    if "relative_x" in picked and representation in ("summary", "summary_reference"):
        picked["relative_x"] = side(picked["relative_x"])
    return {"facts": picked, "root": observation["event_id"] if picked else None}


def build_envelope(token, request, fields, representation, delivery):
    observation = token["events"][0]
    detail = project(token, fields, "detail")
    meta = token["metadata"]
    stamp = {"session_id": meta["session_id"], "observed_at_s": observation["observed_at_s"],
             "observation_version": meta["last_sequence"], "request_version": request["version"]}
    envelope = {"stamp": stamp, "representation": representation}
    record = encode({"stamp": stamp, **detail})
    if representation != "reference":
        envelope["inline"] = project(token, fields, representation)
    if delivery == "demand":
        envelope["reference"] = hashlib.sha256(record).hexdigest()
    return envelope, record


def pipeline(token, request, variant, mode, fetch, omitted=None, *, receiver=judge, audit=None, selection=None):
    start = perf_counter_ns()
    observation = token["events"][0]
    facts = {key: value for key, value in observation["bundle"].items() if key != omitted}
    fields, representation, delivery = select(request, EARLY_TABLE if mode == "early" else TABLE)
    if mode in ("full", "trace_A"):
        representation, delivery = "detail", "complete"
        if mode == "trace_A":
            traced = set()
            answer(facts, request, "A", traced)
            fields = traced
        else:
            fields = facts
    if selection is not None:
        fields, representation, delivery = selection
    if omitted is not None:
        fields = set(fields) - {omitted}
    envelope, record = build_envelope(token, request, fields, representation, delivery)
    stamp = envelope["stamp"]
    wire = encode(envelope)
    received = load_json(wire)
    if received["stamp"] != stamp:
        raise ValueError("Request and observation stamps must match")
    inline = received.get("inline", {"facts": {}, "root": None})
    actual = answer(inline["facts"], request, variant, receiver=receiver)
    request_bytes = response_bytes = 0
    decision_ticks = 0
    if actual == HOLD and "reference" in received:
        request_bytes = len(encode({"reference": received["reference"], "stamp": stamp}))
        decision_ticks = min(fetch["ticks"], request["deadline"]) if fetch["available"] else request["deadline"]
        if fetch["available"]:
            reply = load_json(record)
            if fetch.get("old"):
                reply["stamp"]["request_version"] -= 1
            reply_wire = encode(reply)
            response_bytes = len(reply_wire)
            if (fetch["ticks"] <= request["deadline"] and reply["stamp"] == stamp
                    and hashlib.sha256(reply_wire).hexdigest() == received["reference"]):
                inline = reply
                actual = answer(inline["facts"], request, variant, receiver=receiver)
    if audit is not None:
        without_link = {key: value for key, value in envelope.items() if key != "reference"}
        base = len(encode(without_link))
        envelope_only = {key: value for key, value in without_link.items() if key != "inline"}
        audit.update(primary_envelope_bytes=len(encode(envelope_only)),
                     inline_bytes=base - len(encode(envelope_only)),
                     reference_bytes=len(wire) - base, request_bytes=request_bytes,
                     response_bytes=response_bytes, simulated_decision_ticks=decision_ticks)
    return (actual, len(inline["facts"]), bool(inline["root"]), len(wire),
            request_bytes + response_bytes, (perf_counter_ns() - start) / 1000)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    suite = load_json(args.fixture.read_bytes())
    rows = []
    for case in suite["cases"]:
        request = {**suite["defaults"], **case["request"]}
        token = pack_frames([synthetic_observation(case["id"], case["facts"])], {})[0]
        for variant, expected in case["expected"].items():
            for mode in ("full", "trace_A", "early", "contract"):
                for omitted in (None, *case.get("ablate", [])) if mode == "full" else (None,):
                    value, count, rooted, primary, extra, us = pipeline(token, request, variant, mode, case["fetch"], omitted)
                    reference = case.get("ablation_expected", {}).get(variant, {}).get(omitted, expected)
                    rows.append(dict(case=case["id"], work=request["work"], purpose=request["purpose"],
                                     receiver=variant, mode=mode, omitted=omitted or "", expected=reference,
                                     actual=value, correct=int(value == reference), hold=int(value == HOLD),
                                     appropriate_hold=int(value == HOLD and (reference == HOLD
                                          or (mode in ("early", "contract") and case.get("reference_fault", False)))),
                                     false_assertion=int(value != HOLD and value != reference),
                                     fields=count, resolved_root=int(rooted), primary_bytes=primary,
                                     fetch_bytes=extra, total_bytes=primary + extra, processing_us=us))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(suite['cases'])} cases, {len(rows)} comparisons")


if __name__ == "__main__":
    main()
