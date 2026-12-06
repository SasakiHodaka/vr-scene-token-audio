"""Compare attachment representations and prepare an unverified catalog for review."""
import argparse
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from attachment_representation import (METHODS, checkpoint, choose, fingerprint, is_connection,
                                       offer, quotes, reconstruct, stamp)
from unity_observation_pipeline import Receiver, deliver, encode, produce, read_observations


def review_candidates(records):
    parts = {}
    phases = {}
    for event in records:
        if event["kind"] == "process":
            phases.setdefault(event["process_id"], []).append({
                "state": event["process_state"], "event_id": event["event_id"]})
        part = event.get("object_id")
        if not part or not is_connection(event, part):
            continue
        row = parts.setdefault(part, {"observed_targets": {}, "kind": "unverified"})
        target = event.get("target_id")
        if target:
            row["observed_targets"].setdefault(target, []).append(event["event_id"])
    return {"complete": False, "parts": parts, "observed_sdk_phases": phases,
            "basis": "Observed candidates. Confirm drone role, correct target and process independently."}


def compare(packet, part, points, annotated=None):
    rows = []
    for at in points:
        base_at = at - 1
        base_receiver = Receiver(encode(deliver(packet, "W", base_at)))
        cache = checkpoint(base_receiver, part)
        expected = stamp(packet["metadata"], at, part)
        current = checkpoint(Receiver(encode(deliver(packet, "W", at))), part)
        truth = current["cell"]["value"] if current else None
        for contract in ("F", "W", "R"):
            delivery = deliver(packet, contract, at)
            if delivery is None:
                continue
            receiver = Receiver(encode(delivery))
            for cached in (None, cache) if cache else (None,):
                for proof in ("state", "root", "transition", "independent"):
                    candidates = offer(receiver, part, cached["stamp"] if cached else None, proof)
                    listing = quotes(candidates)
                    selection = choose(listing, proof, fingerprint(cached) if cached else None)
                    answers = {}
                    for method in METHODS:
                        message = candidates.get(method)
                        wire = encode(message) if message else b""
                        answer = reconstruct(json.loads(wire) if wire else None, expected, proof, cached)
                        if answer["status"] == "known" and answer["value"] != truth:
                            raise ValueError("Decoded state differs from the recorded current state")
                        answers[method] = {"status": answer["status"], "bytes": len(wire), "answer": answer}
                    # Same representations and checks are made available to a general search baseline.
                    ranks = [(answers[m]["bytes"], m) for m in METHODS if answers[m]["status"] == "known"]
                    generic = min(ranks)[1] if ranks else None
                    selected = selection["method"]
                    rows.append({"at": at, "coverage": contract, "cached": cached is not None, "proof": proof,
                                 "selected": selected, "reason": selection["reason"], "generic": generic,
                                 "status": answers[selected]["status"] if selected else "hold",
                                 "matches_independent_annotation": (
                                     answers[selected]["answer"]["value"] == annotated[str(at)]
                                     if annotated is not None and selected and answers[selected]["status"]=="known"
                                     else None),
                                 "offers_bytes": len(encode(listing)), "candidates": answers})
    return rows


def main(source, report, part, annotation_path):
    records = read_observations(source)
    catalog = review_candidates(records)
    packet = produce(records, {})
    annotation = json.loads(annotation_path.read_bytes()) if annotation_path else None
    if annotation:
        if not annotation.get("provenance") or not annotation.get("part") or not annotation.get("expected"):
            raise ValueError("Annotation requires provenance, part, and expected states by interval")
        if part and part != annotation["part"]:
            raise ValueError("Part and annotation scope differ")
        part = annotation["part"]
    if not part:
        part = next(e["object_id"] for e in records
                    if e["kind"] == "operation" and e["action"] == "attach" and e.get("target_id"))
    eligible = [f["index"] for f in packet["tokens"] if f["index"] >= 3 and
                any(is_connection(e, part) and e.get("target_id") for e in f["events"])]
    if annotation:
        points = sorted({int(at) for at in annotation["expected"]})
        if any(at < 3 or at >= len(packet["tokens"]) for at in points):
            raise ValueError("Annotation intervals must support all three received histories")
    else:
        if not eligible:
            raise ValueError("No target-connected observation in the declared part scope")
        points = sorted(set([eligible[0], eligible[-1], len(packet["tokens"]) - 1]))
    rows = compare(packet, part, points, annotation["expected"] if annotation else None)
    with report.open("xb") as fh:
        fh.write(encode({"source_sha256": sha256(source.read_bytes()).hexdigest(), "part": part,
                         "points": points, "catalog_review": catalog, "rows": rows,
                         "annotation_sha256": sha256(annotation_path.read_bytes()).hexdigest() if annotation else None,
                         "annotation_provenance": annotation["provenance"] if annotation else None}))
    print("Points:", points, "part:", part, "candidate parts:", len(catalog["parts"]))
    for proof in ("state", "root", "transition", "independent"):
        group = [r for r in rows if r["proof"] == proof]
        print(proof, len(group), dict(Counter((r["selected"] or "hold") for r in group)),
              "known", sum(r["status"] == "known" for r in group),
              "generic parity", sum(r["selected"] == r["generic"] for r in group))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--part")
    parser.add_argument("--annotations", type=Path, help="Independent expected states keyed by interval")
    args = parser.parse_args()
    main(args.observations, args.report, args.part, args.annotations)
