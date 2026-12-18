"""Offline, paired E1 extension. Never changes the original captures or profiles."""
import json
import math
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import e1_pc as pc
from scene_token_projection_increment import fingerprint

study = pc.study
PARTS = ("magnetic-leg", "upper-board")


def boundary(rows):
    if not rows or rows[0]["kind"] != "session_start" or rows[-1]["kind"] != "session_end":
        raise ValueError("Incomplete PC recording")
    seen = set()
    start = rows[0]
    source = {k: start[k] for k in ("session_id", "clock_id", "coordinate_frame", "schema")}
    last = -math.inf
    for i, row in enumerate(rows, 1):
        t = row["observed_at_s"]
        if (any(row[k] != v for k, v in source.items()) or row["sequence"] != i
                or not math.isfinite(t) or t < last or not row["event_id"] or row["event_id"] in seen
                or (i > 1 and row["kind"] == "session_start")
                or (i < len(rows) and row["kind"] == "session_end")):
            raise ValueError("Inconsistent capture")
        seen.add(row["event_id"])
        last = t
    return dict(source, end_s=last, version=fingerprint(rows))


def counts(rows):
    if any(r["kind"] == "gap" or r.get("known") is not True for r in rows):
        return None
    result = {p: 0 for p in PARTS}
    for r in rows:
        if r["kind"] == "operation" and r["action"] == "grab":
            if r.get("object_id") not in result:
                return None
            result[r["object_id"]] += 1
    return result


def request(base, part):
    if part not in PARTS:
        raise ValueError("Outside PC task")
    return dict(version=base["source"]["version"], part=part)


def serve(rows, query):
    if query["version"] != boundary(rows)["version"] or query["part"] not in PARTS:
        raise ValueError("Wrong source or part")
    totals = counts(rows)
    if totals is None:
        return dict(query, events=None)
    ids = [r["event_id"] for r in rows if r["kind"] == "operation"
           and r["action"] == "grab" and r["object_id"] == query["part"]]
    return dict(query, events=ids)


def accept(base, part, reply):
    if {k: reply[k] for k in ("version", "part")} != request(base, part):
        raise ValueError("Stale or unrelated response")
    ids = reply["events"]
    if ids is None or "history" not in base["data"]:
        return None
    if (not isinstance(ids, list) or any(not isinstance(e, str) or not e for e in ids)
            or len(set(ids)) != len(ids) or len(ids) > base["data"]["history"]["grab_count"]):
        raise ValueError("Invalid evidence list")
    return len(ids)


def candidate(base):
    history = base["data"].get("history")
    if history is None:
        return dict(status="unknown")
    ids = history["rejected"]
    return dict(status="review" if ids else "no_rejection", evidence_ids=ids,
                action="check_attempts" if ids else None, requires_approval=True)


def wire(item):
    return json.loads(study.encode(item))


def compare(rows):
    source = boundary(rows)
    packet = study.produce(rows, {})
    totals = counts(rows)
    variants = {}
    for mode in ("summary_count", "history", "parts"):
        data = study.project(rows, packet, "summary" if mode == "parts" else mode)
        if totals is None:
            data.pop("history", None)
        elif mode == "parts":
            data["history"]["by_part"] = totals
        payload = wire(dict(source=source, data=data))
        answers = pc.answers(payload["data"])
        if mode == "parts" and totals is not None:
            by_part = payload["data"]["history"]["by_part"]
            answers.update(grabs=sum(by_part.values()), board_grabs=by_part["upper-board"])
        variants[mode] = dict(answers=answers, bytes=len(study.encode(payload)))
        if mode == "summary_count":
            base = payload
    part = "upper-board"
    query = wire(request(base, part))
    reply = wire(serve(rows, query))
    answer = accept(base, part, reply)
    extra = dict(variants["summary_count"]["answers"])
    if answer is not None:
        extra["board_grabs"] = answer
    variants["fetch"] = dict(answers=extra, bytes=variants["summary_count"]["bytes"]
                             + len(study.encode(query)) + len(study.encode(reply)))
    for group in study.GROUPS:
        reduced = dict(base["data"])
        reduced.pop(group, None)
        variants["drop_" + group] = dict(answers=pc.answers(reduced),
                                          bytes=len(study.encode(dict(source=source, data=reduced))))
    return dict(source=source, variants=variants, support=candidate(base), reply=reply)


def run(folder):
    data = json.loads((folder / "results.json").read_text(encoding="utf8"))
    totals = {}
    records = {}
    for trial in data["trials"]:
        name = trial["name"]
        rows = study.read_observations(folder / (name + ".jsonl"))
        result = compare(rows)
        records[name] = result
        for mode, item in result["variants"].items():
            score = totals.setdefault(mode, Counter())
            score["bytes"] += item["bytes"]
            for group in trial["truth"].values():
                score.update(pc.score(item["answers"], group))
    dest = folder.parent / datetime.now().strftime("e1-parts-%Y%m%d-%H%M%S-%f")
    dest.mkdir()
    (dest / "comparison.json").write_text(json.dumps(dict(totals=totals, records=records)), encoding="utf8")
    print(dest, json.dumps(totals))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
