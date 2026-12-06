"""Run the independent-label five-element ablation and emit per-judgment minima."""
import argparse
import math
from collections import Counter
from hashlib import sha256
from pathlib import Path

from scene_token_ablation import CONTRACT, ELEMENTS, minima, run
from unity_observation_pipeline import encode, load_json, produce, read_observations


def report(packet, design):
    rows = run(packet, design)
    grouped = {}
    for row in rows:
        grouped.setdefault((row["case"], row["condition"]), []).append(row)
    summary = []
    baselines = []
    for (case, condition), group in grouped.items():
        matrix = [r for r in group if r["metadata_removed"] is None]
        counts = Counter(r["status"] for r in matrix)
        full = next(r for r in matrix if len(r["elements"]) == 5)
        summary.append({"case": case, "condition": condition, "counts": dict(counts),
                        "answer_available": matrix[0]["label_has_answer"],
                        "unexpected_full_hold": full["status"] == "hold" and full["label_has_answer"],
                        "holds_with_answer_label": sum(r["status"] == "hold" and r["label_has_answer"] for r in matrix),
                        "minima": minima(matrix)})
        available = {frozenset(r["elements"]): r for r in matrix}
        q = full["q"]
        # Predetermined selection, independent of the observed answers and labels.
        dynamic = ({"state"} if q in {"Q1", "Q3", "Q5", "Q7", "Q8", "Q10"} else
                   {"state", "relations"} if q in {"Q11", "Q12"} else
                   {"events", "relations"} if q in {"Q13", "Q14"} else {"events"})
        dynamic.add("metadata")
        external = full["root_mode"] == "external"
        if external:
            dynamic.add("references")
        policy = {
            "fixed": set(ELEMENTS),
            "structured-log": {"events", "metadata"},
            "dynamic": dynamic,
        }
        for mode, fields in policy.items():
            row = available[frozenset(fields)]
            baselines.append({"case": case, "condition": condition, "mode": mode,
                              "status": row["status"], "bytes": row["bytes"],
                              "elapsed_ns": row["elapsed_ns"]})
    return {"provenance": design["provenance"], "contract": {
        q: [meaning, sorted(meta), coverage] for q,(meaning,meta,coverage) in CONTRACT.items()
    }, "rows": rows, "summary": summary, "baselines": baselines}


def human_decisions(design, observations):
    """Score recorded decisions after collection, without putting labels in the participant view."""
    cases = {case["id"]: case for case in design["cases"]}
    seen, scored = set(), []
    for row in observations:
        identity = tuple(row[k] for k in ("participant", "case", "condition", "mode"))
        elapsed = row["elapsed_ms"]
        if (not all(isinstance(x,str) and x for x in identity) or identity in seen
                or type(elapsed) not in (int,float) or not math.isfinite(elapsed) or elapsed < 0):
            raise ValueError("Invalid or repeated participant decision")
        if "clarifications" in row and (type(row["clarifications"]) is not int or row["clarifications"] < 0):
            raise ValueError("Invalid clarification count")
        if "root_checked" in row and type(row["root_checked"]) is not bool:
            raise ValueError("Invalid root inspection flag")
        seen.add(identity)
        if row["condition"] not in ("F", "W", "RA", "RE"):
            raise ValueError("Unknown participant delivery condition")
        expectation = cases[row["case"]]["expected"]
        truth = expectation.get(row["condition"], expectation.get("all"))
        if not isinstance(truth, dict) or row["decision"] not in ("answer", "hold"):
            raise ValueError("Missing label or invalid participant decision")
        if row["decision"] == "hold":
            status = "missed" if "value" in truth else "hold"
        else:
            status = ("correct" if "value" in truth and row["value"] == truth["value"]
                      and set(truth.get("roots",())) <= set(row.get("roots",())) else "wrong")
        scored.append({**row, "status": status})
    return scored


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "labels", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--human-decisions", type=Path, help="JSON array of previously recorded participant decisions")
    args = parser.parse_args()
    labels = load_json(args.labels.read_bytes())
    if not labels.get("provenance") or not labels.get("cases"):
        parser.error("Independent label provenance and cases are required")
    result = report(produce(read_observations(args.source), {}), labels)
    result.update(source_sha256=sha256(args.source.read_bytes()).hexdigest(),
                  labels_sha256=sha256(args.labels.read_bytes()).hexdigest(),
                  protocol_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                   for name in ("compare_scene_token_ablation.py", "scene_token_ablation.py")})
    if args.human_decisions:
        result["human_decisions"] = human_decisions(labels, load_json(args.human_decisions.read_bytes()))
    with args.output.open("xb") as out:
        out.write(encode(result))
