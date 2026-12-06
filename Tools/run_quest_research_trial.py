"""Run the frozen Quest evaluations and collect transport measurements without mixing clock domains."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys

from compare_integrated_composition import analyze as analyze_integrated
from compare_publication_schedules import analyze as analyze_schedules
from compare_publication_sensitivity import variants as publication_variants
from scene_token_composition_view import compare as compare_composition
from scene_token_pc_preview import render_comparison, render_preview
from unity_observation_pipeline import Receiver, deliver, encode, has_automation_markers, load_json, produce, read_observations

TOOLS = Path(__file__).resolve().parent


def describe(path):
    return {"path": str(path), "sha256": sha256(path.read_bytes()).hexdigest()}


def inspect_capture(path, different_from=None, *, observations=None):
    if observations is None:
        observations = read_observations(path)
    meta = observations[0]
    if meta["session_id"] == different_from:
        raise ValueError("The session matches the earlier capture")
    phases = {}
    operations, speech, relations = Counter(), Counter(), Counter()
    for row in observations:
        kind = row["kind"]
        if kind == "operation":
            operations[row["action"]] += 1
        elif kind == "process":
            phases[row["process_id"]] = row["process_state"] if row["known"] else None
        elif kind == "speech":
            speech[row["action"]] += 1
        elif kind == "relation":
            relations[row["relation_kind"]] += 1
    return {"session_id": meta["session_id"], "execution_mode": meta["execution_mode"],
            "automation_markers": has_automation_markers(observations),
            **({"support_condition": meta["support_condition"]} if meta.get("support_condition") else {}),
            "closed": observations[-1]["kind"] == "session_end", "observations": len(observations),
            "operations": dict(operations), "last_recorded_phase_states": phases,
            "speech_markers": dict(speech), "relation_markers": dict(relations),
            "declared_source_gaps": sum(row["kind"]=="gap" for row in observations)}


def evaluate(args):
    log = args.log.resolve(strict=True)
    if args.evidence_kind == "new-quest" and not args.different_from:
        raise ValueError("For a new Quest trial, specify the earlier session with --different-from")
    observations = read_observations(log)
    capture = inspect_capture(log, args.different_from, observations=observations)
    if args.evidence_kind == "new-quest" and (
            capture["execution_mode"] != "unity_runtime_unverified" or capture["automation_markers"]):
        raise ValueError("Automated or archived captures cannot be evaluated as a new Quest trial")
    if not capture["closed"]:
        raise ValueError("Use a closed observation session")
    comparison_path = getattr(args, "composition", None)
    comparison_only = getattr(args, "composition_only", False)
    if not comparison_only and not args.task:
        raise ValueError("--task is required for the frozen evaluations")
    if args.task and args.task not in capture["last_recorded_phase_states"]:
        raise ValueError("The specified SDK process does not occur in the capture")
    annotations = {name: getattr(args, name).resolve(strict=True) for name in
                   ("compound", "attachment", "ablation") if getattr(args, name)}
    if comparison_only and (not comparison_path or annotations):
        raise ValueError("--composition-only requires --composition and no legacy annotations")
    comparison = None
    if comparison_path:
        design = load_json(comparison_path.read_bytes())
        packet = produce(observations, {})
        comparison = compare_composition(packet, design)
        comparison.update(declared_evidence_kind=args.evidence_kind, source=describe(log),
                          design=describe(comparison_path))
        kinds = {row["kind"] for row in observations}
        if {"operation", "process"} <= kinds and "gap" not in kinds and observations[-1]["observed_at_s"] > 0:
            comparison["publication"] = {
                "granularity": analyze_schedules(observations),
                "integrated": analyze_integrated(observations),
            }
            if getattr(args, "publication_sensitivity", False):
                comparison["publication"]["sensitivity"] = [
                    {"shape": shape, "synthetic_additions": count,
                     "result": comparison["publication"]["integrated"] if count == 0 else analyze_integrated(rows)}
                    for shape, count, rows in publication_variants(observations)
                ]
    args.output.mkdir(parents=True, exist_ok=False)
    composition_summary = None
    if comparison:
        (args.output / "composition.json").write_bytes(encode(comparison))
        cursor = max(row["at"] for row in comparison["rows"])
        receiver = Receiver(encode(deliver(packet, "W", cursor)))
        (args.output / "pc-preview.html").write_text(render_preview(receiver, 5, comparison=True), encoding="utf8")
        composition_summary = {
            "report": "composition.json", "view": "composition.html", "preview": "pc-preview.html",
            "answers": dict(Counter(row["answer"]["status"] for row in comparison["rows"])),
            "scores": dict(Counter(row["score"] for row in comparison["rows"] if row["score"])),
        }
    runs = []
    jobs = [
        ("basic", "compare_live_judgment.py", lambda p: [log, p, "--task", args.task]),
        ("compound", "compare_compound_judgment.py", lambda p: [log, annotations["compound"], p]),
        ("attachment", "compare_attachment_representations.py", lambda p: [log, p, "--annotations", annotations["attachment"]]),
        ("ablation", "compare_scene_token_ablation.py", lambda p: [log, annotations["ablation"], p]),
    ]
    for name, script, parameters in (() if comparison_only else jobs):
        if name != "basic" and name not in annotations:
            runs.append({"name": name, "status": "waiting-for-independent-annotation"})
            continue
        report = args.output / f"{name}.json"
        command = [sys.executable, "-X", "utf8", "-B", str(TOOLS / script), *map(str, parameters(report))]
        process = subprocess.run(command, capture_output=True, encoding="utf8")
        (args.output / f"{name}.txt").write_text(process.stdout + process.stderr, encoding="utf8")
        data = json.loads(report.read_bytes()) if report.exists() else {}
        counters = Counter(row.get("status", "unclassified") for row in data.get("rows", ()))
        groups = {}
        for row in data.get("rows", ()):
            mode = row.get("mode") or row.get("proof") or "ablation"
            condition = row.get("profile") or row.get("contract") or row.get("condition") or row.get("coverage") or "—"
            groups.setdefault((mode, condition), Counter())[row.get("status", "unclassified")] += 1
        independently_annotated = [r["matches_independent_annotation"] for r in data.get("rows", ())
                                   if r.get("matches_independent_annotation") is not None]
        runs.append(dict(name=name, status="finished" if process.returncode==0 else "failed",
                         report=report.name if data else None, counts=dict(counters),
                         groups=[{"mode":mode,"condition":condition,"counts":dict(counts)}
                                 for (mode,condition),counts in groups.items()],
                         independent_matches=sum(independently_annotated),
                         independent_comparisons=len(independently_annotated)))
    if comparison:
        legacy_reports = {run["name"]: run["report"] for run in runs if run.get("report")}
        (args.output / "composition.html").write_text(render_comparison(comparison, legacy_reports), encoding="utf8")
    return {"source": describe(log), "task": args.task, "capture": capture,
            "declared_evidence_kind": args.evidence_kind,
            "annotations": {name: describe(p) for name,p in annotations.items()}, "runs": runs,
            **({"composition": composition_summary} if composition_summary else {})}


def overview(result):
    lines = ["# Quest評価集計", "", f"申告した出典区分　{result['declared_evidence_kind']}",
             f"セッション　{result['capture']['session_id']}", "",
             "基本比較はSDKログとの一致。元ログに基づく一致と実操作の独立照合は別集計。", ""]
    if "composition" in result:
        summary = result["composition"]
        lines.extend(["## 意味内容の構成比較", "", "[PC比較画面](composition.html) · [全比較JSON](composition.json)",
                      "", f"回答・保留の件数 {summary['answers']}",
                      f"注釈との照合 {summary['scores']}" if summary["scores"] else "注釈との照合なし。", ""])
    for run in result["runs"]:
        lines.extend([f"## {run['name']} — {run['status']}", ""])
        if "groups" not in run:
            lines.extend(["独立注釈の入力待ち。", ""])
            continue
        counts = ", ".join(f"{k} {v}" for k,v in sorted(run["counts"].items()))
        lines.extend([counts or "照合なし",
                      f"独立接続注釈との一致 {run['independent_matches']}/{run['independent_comparisons']}"
                      if run["independent_comparisons"] else "接続の独立注釈との直接照合なし。", "",
                      "| 方式・根拠 | 受信条件 | 判定件数 |", "|---|---|---|"])
        for group in run["groups"]:
            detail=", ".join(f"{k} {v}" for k,v in sorted(group["counts"].items()))
            lines.append(f"| {group['mode']} | {group['condition']} | {detail} |")
        lines.append("")
    return "\n".join(lines)


def summarize_network(transfer_path, display_path=None):
    rows = [json.loads(line) for line in transfer_path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    transfers = [t for row in rows for t in row["transfer"]]
    latency = [t["round_trip_ms"] for t in transfers]
    output = {"batches": len(rows), "http_exchanges": len(transfers),
              "request_body_bytes": sum(t["request_bytes"] for t in transfers),
              "response_body_bytes": sum(t["response_bytes"] for t in transfers),
              "round_trip_median_ms": median(latency) if latency else None,
              "selections": dict(Counter(d.get("selected") or "hold" for row in rows for d in row["decisions"]))}
    if display_path:
        observations = json.loads(display_path.read_bytes())
        keyed = set()
        display = []
        for item in observations:
            key = item["event_id"]
            if not key or key in keyed or item["clock"] != "shared-recording":
                raise ValueError("Each unique source event needs a shared recording clock")
            keyed.add(key)
            t0, t1 = item["observed_frame"], item["displayed_frame"]
            fps = item["fps"]
            if (any(type(v) is not int or v < 0 for v in (t0,t1)) or t1<t0
                    or type(fps) not in (int,float) or not math.isfinite(fps) or fps <= 0):
                raise ValueError("Invalid recording frame index or rate")
            display.append({"event_id": key, "observed_to_display_ms": (t1-t0)*1000/fps,
                            "frame_resolution_ms": 1000/fps})
        output["display_measurements"] = display
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    choices = parser.add_subparsers(dest="action", required=True)
    trial = choices.add_parser("evaluate")
    trial.add_argument("log", type=Path)
    trial.add_argument("output", type=Path)
    trial.add_argument("--task", help="Observed SDK process ID required by the frozen evaluations")
    trial.add_argument("--evidence-kind", default="unspecified",
                       choices=("unspecified", "saved-quest", "new-quest", "synthetic"))
    trial.add_argument("--different-from", help="Earlier session ID that this capture must differ from")
    for option in ("compound", "attachment", "ablation"):
        trial.add_argument("--"+option, type=Path)
    trial.add_argument("--composition", type=Path, help="Session-bound semantic comparison requests")
    trial.add_argument("--composition-only", action="store_true", help="Skip the frozen legacy evaluations")
    trial.add_argument("--publication-sensitivity", action="store_true",
                       help="With --composition, probe synthetic process-notification density")
    network = choices.add_parser("network")
    network.add_argument("transfer", type=Path)
    network.add_argument("--display", type=Path)
    inspect = choices.add_parser("inspect")
    inspect.add_argument("log", type=Path)
    inspect.add_argument("--different-from")
    args = parser.parse_args()
    if args.action == "evaluate":
        result = evaluate(args)
    elif args.action == "inspect":
        result = inspect_capture(args.log, args.different_from)
    else:
        result = summarize_network(args.transfer, args.display)
    if args.action == "evaluate":
        (args.output / "manifest.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf8")
        (args.output / "overview.md").write_text(overview(result), encoding="utf8")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.action == "evaluate" and any(row["status"]=="failed" for row in result["runs"]):
        raise SystemExit(1)
