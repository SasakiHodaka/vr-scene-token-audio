"""Evaluate Q7–Q14 with independent labels and shared receiver semantics."""
import argparse
import hashlib
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from scene_token_judgment import ALL, execute, project
from unity_observation_pipeline import Receiver, deliver, encode, load_json, produce, read_observations

MODES = ("state", "events", "fixed", "dynamic", "purpose")
PROFILES = {"F": "full", "W": "latest", "R": "gap"}


def compare(packet, labels):
    rows = []
    seen = set()
    for case in labels["cases"]:
        if case["id"] in seen:
            raise ValueError("Duplicate annotation case ID")
        seen.add(case["id"])
        for contract, coverage in PROFILES.items():
            delivery = deliver(packet, contract, case["at"])
            if delivery is None:
                continue
            receiver = Receiver(encode(delivery))
            for mode in MODES:
                request = {**case["request"], "catalog": labels.get("catalog"),
                           "coverage": coverage, "mode": mode}
                durations = []
                for _ in range(3):
                    start = perf_counter_ns()
                    payload, answer, _ = execute(receiver, request)
                    size = len(encode(payload))
                    durations.append(perf_counter_ns() - start)
                known = answer["status"] == "known"
                truth = case["expected"].get(contract, case["expected"].get("all"))
                if not isinstance(truth, dict):
                    raise ValueError(f"Missing annotation for {case['id']}/{contract}")
                if known and "value" not in truth:
                    status = "wrong"
                elif known:
                    status = ("correct" if answer["value"] == truth["value"]
                              and set(truth.get("roots", ())) <= set(answer["evidence_ids"])
                              and not answer["missing_evidence_ids"] else "wrong")
                else:
                    status = "hold"
                rows.append(dict(case=case["id"], contract=contract, mode=mode, status=status,
                                 answer=answer, selection=payload["selection"], bytes=size,
                                 elapsed_ns=median(durations), label_has_answer=bool(truth and "value" in truth),
                                 required_roots_present=(set(truth["roots"]) <= set(answer["records"])
                                                         if truth.get("roots") else None)))
    return rows


def workload(packet, labels):
    """Count complete JSON responses for same-window replay, with optional exact-response reuse."""
    grouped = {}
    for case in labels["cases"]:
        grouped.setdefault(case["at"], []).append(case["request"])
    rows = []
    for at, requests in grouped.items():
        receiver = Receiver(encode(deliver(packet, "F", at)))
        for mode in ("fixed", "dynamic", "purpose"):
            responses = [execute(receiver, {**r, "catalog": labels.get("catalog"),
                         "coverage": "full", "mode": mode})[0] for r in requests]
            selections = [p["selection"] for p in responses]
            # For caching count exact repeated Token bodies, holding the transport/framing constant.
            bodies = [encode(p["token"]) for p in responses]
            union = ALL if mode == "fixed" else set().union(*(x["fields"] for x in selections))
            batch = project(receiver, {**selections[0], "fields": sorted(union)})
            rows.append(dict(at=at, mode=mode, requests=len(requests),
                             sequential_bytes=sum(map(len, bodies)),
                             cached_bytes=sum(map(len, set(bodies))),
                             batch_bytes=len(encode(batch["token"]))))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("labels", type=Path, help="Independent annotation JSON, with provenance, cases, and optional catalog")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    labels = load_json(args.labels.read_bytes())
    if not labels.get("provenance") or not labels.get("cases"):
        parser.error("Labels require provenance and cases")
    packet = produce(read_observations(args.observations), {})
    report = {"provenance": labels["provenance"], "rows": compare(packet, labels), "workload": workload(packet, labels),
              "source_sha256": hashlib.sha256(args.observations.read_bytes()).hexdigest(),
              "labels_sha256": hashlib.sha256(args.labels.read_bytes()).hexdigest(),
              "protocol_sha256": {name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                  for name in ("compare_compound_judgment.py", "scene_token_judgment.py")}}
    with args.output.open("xb") as stream:
        stream.write(encode(report))
