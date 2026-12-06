"""Synthetic-only context/1 benchmark. Does not read or run Unity or Quest."""
import argparse
import hashlib
import math
import platform
import statistics
import time
from pathlib import Path

from context_scene_token import FORMATS, SCHEMA, Receiver, materialize, produce
from offline_scene_token import encode, equal, load_json, validate
from scene_token_validation import load_truth, score, work_answer


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate_case(document, catalog, truth, extras, width=1., repeats=20):
    if type(repeats) is not int or not 1 <= repeats <= 1000:
        raise ValueError("Invalid repetitions")
    if document["session_id"] != extras["session_id"] or extras["annotation_status"] != "author_draft":
        raise ValueError("Only matching, explicitly author-draft annotations are supported")
    queries = [{**q, "kind": "state"} for q in truth["state_queries"]] + extras["queries"]
    ids = set()
    for q in queries:
        if q["query_id"] in ids or not isinstance(q["query_id"], str) or not q["query_id"]:
            raise ValueError("Duplicate/invalid query ID")
        ids.add(q["query_id"])
        common = {"query_id", "kind", "at_sequence", "expected"}
        fields = {"state": {"domain", "entity", "field"}, "event": {"event_id", "field"},
                  "relation": {"edge_id", "field"}}.get(q["kind"])
        if fields is None or set(q) != common | fields or type(q["at_sequence"]) is not int or q["at_sequence"] < 0:
            raise ValueError("Invalid context query")
    refs = [{k: v for k, v in q.items() if k not in ("expected", "query_id")} for q in queries]
    expected = [q["expected"] for q in queries]
    work_refs = [{k: q[k] for k in ("at_sequence", "kind", "args")} for q in truth["tasks"]]
    samples, results, artifacts = {f: [] for f in FORMATS}, {}, {}
    common_samples = []
    for repeat in range(-3, repeats):
        t0 = time.perf_counter_ns()
        facts = materialize(document, catalog)
        common_ms = (time.perf_counter_ns()-t0)/1e6
        if repeat >= 0:
            common_samples.append(common_ms)
        for fmt in (FORMATS if repeat % 2 == 0 else tuple(reversed(FORMATS))):
            t0 = time.perf_counter_ns()
            packet = produce(facts, fmt, width)
            t1 = time.perf_counter_ns()
            wire = encode(packet)
            t2 = time.perf_counter_ns()
            receiver = Receiver(wire)
            t3 = time.perf_counter_ns()
            answers = [receiver.query(q) for q in refs]
            t4 = time.perf_counter_ns()
            index_wire = encode(receiver.index)
            t5 = time.perf_counter_ns()
            if repeat >= 0:
                samples[fmt].append([common_ms, (t1-t0)/1e6, (t2-t1)/1e6,
                                     (t3-t2)/1e6, (t5-t4)/1e6, (t4-t3)/1e6, common_ms+(t5-t0)/1e6])
            # Ground truth and canonical consistency checks are outside measured query time.
            group_scores = {kind: score([a for a, q in zip(answers, queries) if q["kind"] == kind],
                                        [q["expected"] for q in queries if q["kind"] == kind])
                            for kind in ("state", "event", "relation")}
            work_actual = [work_answer(receiver.document, q) for q in work_refs]
            result = {"query_scores": group_scores, "all_queries": score(answers, expected),
                      "legacy_work_quality_only": score(work_actual, [q["expected"] for q in truth["tasks"]]),
                      "canonical_roundtrip_exact": receiver.canonical() == facts,
                      "wire_bytes": len(wire), "auxiliary_index_json_bytes": len(index_wire),
                      "logical_wire_plus_index_bytes": len(wire)+len(index_wire),
                      "checkpoint_count": len(receiver.snapshots),
                      "answers": [{"query_id": q["query_id"], "kind": q["kind"], "actual": a,
                                   "expected": q["expected"], "matches": equal(a, q["expected"])}
                                  for q, a in zip(queries, answers)]}
            if fmt in results and any(results[fmt][k] != result[k] for k in result):
                raise ValueError("Nondeterministic result")
            results[fmt] = result
            artifacts[fmt] = (wire, index_wire, encode(receiver.canonical()))
    for fmt in FORMATS:
        results[fmt]["timing_samples_ms"] = samples[fmt]
        results[fmt]["timing_ms"] = {name: {"median": statistics.median(row[j] for row in samples[fmt]),
                                              "p95": sorted(row[j] for row in samples[fmt])[math.ceil(.95*repeats)-1]}
                                          for j, name in enumerate(("common_materialize", "format_generate", "encode", "restore_validate_index", "auxiliary_index_encode", "query", "charged_total"))}
    reference_answers = results["indexed_log"]["answers"]
    return {"session_id": document["session_id"], "provenance": "synthetic", "window_s": width,
            "records": len(facts["records"]), "relation_assertions": sum(len(r["relations"]) for r in facts["records"]),
            "repeats": repeats, "warmups": 3, "annotation_status": "author_draft",
            "common_materialize_samples_ms": common_samples,
            "representations_agree": all(results[f]["answers"] == reference_answers for f in FORMATS),
            "variants": results}, artifacts


def run(suite_path, annotations_path, catalog_path, output, width=1., repeats=20):
    suite_path, annotations_path, catalog_path, output = [Path(p).resolve() for p in (suite_path, annotations_path, catalog_path, output)]
    if output.exists():
        raise FileExistsError(output)
    suite = load_json(suite_path.read_bytes())
    annotations = load_json(annotations_path.read_bytes())
    catalog = load_json(catalog_path.read_bytes())
    if suite["suite_version"] != "avsp-validation/1" or annotations["schema"] != "context-author-queries/1":
        raise ValueError("Unknown suite/annotation version")
    identities, cases, pending = set(), [], []
    hashes = {str(p): sha(p) for p in (suite_path, annotations_path, catalog_path)}
    for case in suite["cases"]:
        obs, gold = [suite_path.parent / case[k] for k in ("observations", "truth")]
        for p in (obs, gold, suite_path, annotations_path, catalog_path):
            if output == p or output in p.parents:
                raise ValueError("Output may not contain input files")
        document = validate(load_json(obs.read_bytes()))
        if document["provenance"] != "synthetic" or document["session_id"] in identities:
            raise ValueError("Synthetic-only suite, unique sessions required")
        identities.add(document["session_id"])
        truth = load_truth(gold, document)
        result, artifacts = evaluate_case(document, catalog, truth, annotations["sessions"][document["session_id"]], width, repeats)
        cases.append(result)
        pending.append(artifacts)
        hashes.update({str(obs): sha(obs), str(gold): sha(gold)})
    if set(annotations["sessions"]) != identities:
        raise ValueError("Annotation session set mismatch")
    summary = {}
    for fmt in FORMATS:
        group = [c["variants"][fmt] for c in cases]
        summary[fmt] = {k: sum(g[k] for g in group) for k in ("wire_bytes", "auxiliary_index_json_bytes", "logical_wire_plus_index_bytes", "checkpoint_count")}
        summary[fmt]["canonical_roundtrip_exact"] = all(g["canonical_roundtrip_exact"] for g in group)
        summary[fmt]["quality"] = {}
        for kind in ("state", "event", "relation"):
            scores = [g["query_scores"][kind] for g in group]
            total, hits = [sum(s[k] for s in scores) for k in ("total", "correct")]
            summary[fmt]["quality"][kind] = {"correct": hits, "known_total": total, "accuracy": hits/total if total else None,
                                             "unknown_expected": sum(s["unknown_expected"] for s in scores),
                                             "unsupported_claims": sum(s["unsupported_claims"] for s in scores)}
        summary[fmt]["legacy_work_correct"] = sum(g["legacy_work_quality_only"]["correct"] for g in group)
        summary[fmt]["legacy_work_total"] = sum(g["legacy_work_quality_only"]["total"] for g in group)
        summary[fmt]["mean_case_median_ms"] = {name: statistics.mean(g["timing_ms"][name]["median"] for g in group)
                                                for name in group[0]["timing_ms"]}
    report = {"schema": SCHEMA, "provenance": "synthetic", "window_s": width, "repeats": repeats,
              "python": platform.python_version(), "platform": platform.platform(), "source_sha256": hashes,
              "implementation_sha256": {name: sha(Path(__file__).parent / name) for name in
                                        ("context_scene_token.py", "run_context_comparison.py", "offline_scene_token.py", "scene_token_validation.py")},
              "independent_human_validation_completed": False, "research_effect_demonstrated": False,
              "cases": cases, "summary": summary}
    output.mkdir(parents=True, exist_ok=False)
    for i, artifacts in enumerate(pending):
        folder = output / str(i)
        folder.mkdir()
        for fmt, (wire, index_wire, restored) in artifacts.items():
            for suffix, content in ((".json", wire), ("-index.json", index_wire), ("-restored.json", restored)):
                (folder / (fmt+suffix)).write_bytes(content)
    (output / "report.json").write_bytes(encode(report))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite", type=Path)
    p.add_argument("annotations", type=Path)
    p.add_argument("catalog", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--window", type=float, default=1.)
    p.add_argument("--repeats", type=int, default=20)
    args = p.parse_args()
    result = run(args.suite, args.annotations, args.catalog, args.output, args.window, args.repeats)
    print(encode(result["summary"]).decode())
