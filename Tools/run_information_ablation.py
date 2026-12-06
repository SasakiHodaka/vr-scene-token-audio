"""Evaluation-only projections of existing Tokens, not a new deployment format.

F contract: the complete issued session prefix is available. Query/truth never
enters generation or projection. Ordered sequence survives clock removal.
"""
import argparse
import copy
import hashlib
import statistics
import time
from pathlib import Path

from context_scene_token import Receiver, materialize, produce
from offline_scene_token import encode, entity, load_json
from scene_token_audio_bridge import AudioReceiver

PROFILES = ("full", "no_state", "no_events", "no_relations", "no_time", "no_evidence")
TIME_KEYS = {"clock_id", "window_s", "left_s", "right_s", "observed_at_s", "occurred_at_s",
             "valid_at_s", "valid_until_s", "unknown_event_times"}
EVIDENCE_KEYS = {"event_id", "event_ids", "evidence_id", "evidence_ids", "basis", "method", "method_version", "id", "unknown_event_times"}


def digest(wire):
    return hashlib.sha256(wire).hexdigest()


def project(packet, profile):
    components = profile.split("+")
    if any(item not in PROFILES for item in components) or (
            len(components) > 1 and ("full" in components or len(set(components)) != len(components))):
        raise ValueError("Unknown ablation profile")
    fields = {"full": set(), "no_state": {"state_end", "before_known"},
                "no_events": {"events", "coverage"}, "no_relations": {"relations", "requires", "object_process"},
                "no_time": TIME_KEYS, "no_evidence": EVIDENCE_KEYS}
    excluded = set().union(*(fields[item] for item in components))
    def walk(value):
        if isinstance(value, dict):
            def retained(k):
                if k in excluded: return False
                # State attribute keys themselves encode [domain, entity, field].
                if "no_evidence" in components and k.startswith("["):
                    parts = load_json(k)
                    if len(parts) == 3 and parts[2] in EVIDENCE_KEYS: return False
                return True
            return {k: walk(v) for k, v in value.items() if retained(k)}
        if isinstance(value, list):
            if "no_evidence" in components and len(value) == 2 and value[0] == "event":
                return ["event", None]
            return [walk(v) for v in value]
        return value
    return walk(packet)


def answer(value=None, reason="available"):
    return {"status": "unknown" if value is None else "known", "value": value, "reason": reason}


class PartialReceiver:
    """Reads retained facts. No unredacted packet, oracle, profile or source lookup."""
    def __init__(self, wire):
        self.packet = load_json(wire)
        p = self.packet["context"]
        self.tokens = p["tokens"]
        self.events_present = all("events" in t for t in self.tokens)
        self.events = [r["event"] for t in self.tokens for r in t.get("events", [])]
        self.latest = {}
        for t in self.tokens:
            if "state_end" in t:
                self.latest = t["state_end"]
        if not any("state_end" in t for t in self.tokens):
            for e in self.events:
                for field, value in e["facts"].items():
                    key = encode([e["domain"], entity(e), field]).decode()
                    self.latest[key] = {"value": value, "observed_at_s": e.get("observed_at_s"), "evidence_id": e.get("event_id")}

    def cell(self, domain, subject, field):
        return self.latest.get(encode([domain, subject, field]).decode())

    def domain_events(self, domain):
        if self.events_present:
            return [e for e in self.events if e["domain"] == domain]
        # Recover event facts from snapshots when provenance and complete derived
        # notification edges certify EVERY event in the domain. If any is hidden
        # between snapshots, return unknown instead of counting a lower bound.
        kind = {"operation": "acts_on", "process": "describes_process", "audio": "spoken_by"}.get(domain)
        if kind is None:
            return None
        witnesses = {}
        for t in self.tokens:
            for edge in t.get("relations", []):
                if edge["kind"] == kind and edge.get("evidence_ids"):
                    witnesses[edge["evidence_ids"][0]] = edge
        # Empty witnesses do not certify that a domain has no unobserved events.
        if not witnesses:
            return [] if all("relations" in t for t in self.tokens) else None
        recovered = {}
        for t in self.tokens:
            for key, c in t.get("state_end", {}).items():
                d, subject, field = load_json(key)
                event_id = c.get("evidence_id")
                if d == domain and event_id in witnesses:
                    edge = witnesses[event_id]
                    row = recovered.setdefault(event_id, {"event_id": event_id, "sequence": edge["known_at_sequence"],
                        "domain": domain, "facts": {}, "occurred_at_s": edge.get("valid_at_s"),
                        "observed_at_s": c.get("observed_at_s")})
                    row["facts"][field] = c["value"]
        required = "state" if domain == "process" else "event"
        if any(eid not in recovered or required not in recovered[eid]["facts"] for eid in witnesses):
            return None
        return sorted(recovered.values(), key=lambda e: e["sequence"])

    def query(self, q):
        kind = q["kind"]
        if kind in ("state", "evidence", "fresh"):
            c = self.cell(q["domain"], q["entity"], q["field"])
            if not c or c["value"] is None:
                return answer(reason="missing-or-explicit-unknown")
            if kind == "state":
                return answer(c["value"])
            if kind == "evidence":
                return answer(c.get("evidence_id"), "source-identity-not-truth-or-trust")
            observed = c.get("observed_at_s")
            return answer(None if observed is None else observed <= q["now"] < observed + q["max_age"], "requires-observation-clock")
        if kind in ("count", "history"):
            events = self.domain_events(q["domain"])
            if events is None:
                return answer(reason="complete-event-history-not-recoverable")
            if kind == "history":
                return answer([e["facts"][q["field"]] for e in events if q["field"] in e["facts"]])
            return answer(sum(e["facts"].get(q["field"]) == q["equals"] for e in events))
        if kind == "physical_before":
            events = self.domain_events(q["domain"])
            if events is None:
                return answer(reason="missing-events")
            by_seq = {e["sequence"]: e for e in events}
            left, right = (by_seq.get(q[k], {}).get("occurred_at_s") for k in ("left_sequence", "right_sequence"))
            return answer(None if left is None or right is None else left < right, "requires-physical-time")
        if kind in ("target", "assigned", "relevant"):
            rows = [r for r in self.packet.get("relations", []) if r["speaker_id"] == q["speaker"] and
                    r["utterance_id"] == q["utterance"] and r["listener_id"] == q["listener"]]
            # Historical declared relation query, not its validity at an unknown clock.
            if len(rows) != 1:
                return answer(reason="missing-or-ambiguous-explicit-relation")
            r = rows[0]
            if kind != "relevant":
                return answer(r["process_id"] if kind == "target" else r["listener_process_id"])
            dependencies = self.packet["context"]["catalog"].get("requires")
            c = self.cell("process", r["listener_process_id"], "state")
            if dependencies is None or not c or c["value"] is None:
                return answer(reason="missing-dependency-or-process-state")
            def reaches(start, goal, seen):
                if start == goal: return True
                if start in seen: return False
                return any(a == start and reaches(b, goal, seen | {start}) for a, b in dependencies)
            return answer(reaches(r["listener_process_id"], r["process_id"], set()) and c["value"] != "completed")
        raise ValueError("Unknown query kind")


def generate_case(case, root):
    source = load_json((root / case["input"]).read_bytes())
    if case["type"] == "audio":
        # Use the existing source and generation pipeline, then verify unredacted wire.
        from scene_token_audio_bridge import generate
        p = load_json(generate(source["document"], source["catalog"], source["relations"]))
        AudioReceiver(encode(p))
    else:
        catalog = load_json((root / case["catalog"]).read_bytes())
        context = produce(materialize(source, catalog), "context", 1.0)
        Receiver(encode(context))
        p = {"context": context, "relations": []}
    return p


def metrics(rows):
    n = len(rows)
    known = [r for r in rows if r["expected"]["status"] == "known"]
    answered = [r for r in rows if r["actual"]["status"] == "known"]
    correct = sum(r["actual"]["status"] == r["expected"]["status"] and r["actual"]["value"] == r["expected"]["value"] for r in rows)
    selective = sum(r["expected"]["status"] == "known" and r["expected"]["value"] == r["actual"]["value"] for r in answered)
    return {"questions": n, "correct": correct, "known_questions": len(known), "answered": len(answered),
            "known_correct": sum(r["actual"]["status"] == "known" and r["actual"]["value"] == r["expected"]["value"] for r in known),
            "unknown_abstained": sum(r["expected"]["status"] == "unknown" and r["actual"]["status"] == "unknown" for r in rows),
            "false_assertions": len(answered)-selective, "accuracy": correct/n if n else None,
            "coverage": len(answered)/n if n else None, "selective_accuracy": selective/len(answered) if answered else None}


def run(suite_path, output, repeats=30, combinations=()):
    if type(repeats) is not int or repeats < 1:
        raise ValueError("Positive repeat count required")
    suite_path, output = Path(suite_path), Path(output)
    suite = load_json(suite_path.read_bytes())
    if suite["annotation_status"] != "author_draft" or suite["contract"] != "F":
        raise ValueError("Only declared author-draft full-history evaluation supported")
    if output.exists():
        raise ValueError("Refusing to overwrite results")
    profiles = tuple(dict.fromkeys((*PROFILES, *combinations)))
    payloads, all_rows, costs, artifacts = {}, {p: [] for p in profiles}, {p: [] for p in profiles}, {}
    source_hashes, truths = {}, {}
    for case in suite["cases"]:
        packet = generate_case(case, suite_path.parent)
        payloads[case["id"]] = packet
        for key in ("input", "catalog", "queries"):
            if key in case:
                file = suite_path.parent / case[key]
                source_hashes[str(file.resolve())] = digest(file.read_bytes())
        truth = load_json((suite_path.parent / case["queries"]).read_bytes())
        truths[case["id"]] = {row["id"]: row["expected"] for row in truth["questions"]}
        if truth["annotation_status"] != "author_draft":
            raise ValueError("Expected author-draft annotation label")
        for profile in profiles:
            begin = time.perf_counter_ns()
            projection = project(packet, profile)
            projection_ns = time.perf_counter_ns()-begin
            wire = encode(projection)
            decoded = PartialReceiver(wire)
            for row in truth["questions"]:
                actual = decoded.query(row["query"])
                all_rows[profile].append({"case": case["id"], "id": row["id"], "family": row["family"],
                                          "query": row["query"], "expected": row["expected"], "actual": actual})
            durations = []
            for i in range(repeats + 3):
                start = time.perf_counter_ns()
                current = PartialReceiver(wire)
                for row in truth["questions"]: current.query(row["query"])
                if i >= 3: durations.append((time.perf_counter_ns()-start)/1e6)
            costs[profile].append({"case": case["id"], "projection_bytes": len(wire), "projection_ms_single": projection_ns/1e6,
                                   "decode_and_all_queries_median_ms": statistics.median(durations), "raw_ms": durations})
            artifacts[f"{case['id']}/{profile}.projection.json"] = wire
    comparisons = []
    for pair in suite.get("counterexample_pairs", []):
        a, b = (encode(project(payloads[pair[k]], pair["profile"])) for k in ("left", "right"))
        left_expected = truths[pair["left"]][pair["different_question"]]
        right_expected = truths[pair["right"]][pair["different_question"]]
        if left_expected["status"] != "known" or right_expected["status"] != "known" or left_expected == right_expected:
            raise ValueError("Counterexample requires distinct known expectations")
        comparisons.append({**pair, "projected_bytes_identical": a == b,
                            "left_expected": left_expected, "right_expected": right_expected,
                            "left_sha256": digest(a), "right_sha256": digest(b)})
        if a != b:
            raise ValueError("Counterexample projection not identical")
    # Full representation must first satisfy every frozen expected answer.
    base = metrics(all_rows["full"])
    if base["correct"] != base["questions"]:
        failures = [r for r in all_rows["full"] if (r["actual"]["status"], r["actual"]["value"]) != (r["expected"]["status"], r["expected"]["value"])]
        raise ValueError("Full baseline disagrees with frozen author answers: " + str(failures))
    report = {"contract": "F", "annotation_status": "author_draft", "provenance": "synthetic", "repeats": repeats,
              "suite_sha256": digest(suite_path.read_bytes()), "source_sha256": source_hashes,
              "implementation_sha256": {name: digest((Path(__file__).parent/name).read_bytes()) for name in
                  ("run_information_ablation.py", "context_scene_token.py", "offline_scene_token.py", "scene_token_audio_bridge.py")},
              "projection_sha256": {name: digest(wire) for name, wire in artifacts.items()},
              "counterexamples": comparisons, "variants": {}}
    base_by_id = {(r["case"], r["id"]): r for r in all_rows["full"]}
    for profile, rows in all_rows.items():
        lost = [f"{r['case']}/{r['id']}" for r in rows if base_by_id[r["case"], r["id"]]["actual"]["status"] == "known" and r["actual"]["status"] == "unknown"]
        report["variants"][profile] = {**metrics(rows), "lost_answer_ids": lost, "by_family": {
            f: metrics([r for r in rows if r["family"] == f]) for f in sorted({r["family"] for r in rows})},
            "lost_by_family": {family: sum(r["family"] == family and f"{r['case']}/{r['id']}" in lost for r in rows)
                               for family in sorted({r["family"] for r in rows})},
            "projection_bytes": sum(c["projection_bytes"] for c in costs[profile]), "costs": costs[profile], "answers": rows}
    # Persist only after all checks; no changes to original fixtures or production Tokens.
    output.mkdir(parents=True)
    for name, wire in artifacts.items():
        path = output / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(wire)
    (output / "report.json").write_bytes(encode(report))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("suite"); parser.add_argument("output"); parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument("--combine", action="append", default=[], help="Additional joined profiles, e.g. no_time+no_evidence")
    args = parser.parse_args()
    result = run(args.suite, args.output, args.repeats, args.combine)
    print({p: {k: r[k] for k in ("questions", "correct", "known_correct", "false_assertions", "projection_bytes")} for p, r in result["variants"].items()})
