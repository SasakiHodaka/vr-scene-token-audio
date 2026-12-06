"""File-replay bridge: context Token -> restored application view -> Unity.

Explicit, time-bounded application relations are packaged WITH the context wire.
They are synthetic declarations, never inferred from temporal coincidence.
"""
import argparse
import bisect
import hashlib
import statistics
import time
from pathlib import Path

from context_scene_token import Receiver, materialize, produce
from offline_scene_token import encode, load_json, number

SCHEMA = "scene-token-audio/1"
VIEW = "scene-token-audio-view/1"


def generate(document, catalog, relations, width=1.0):
    return encode({"schema": SCHEMA, "context": produce(materialize(document, catalog), "context", width),
                   "relations": relations})


class AudioReceiver:
    def __init__(self, wire):
        p = load_json(wire)
        if set(p) != {"schema", "context", "relations"} or p["schema"] != SCHEMA:
            raise ValueError("Invalid audio Token envelope")
        self.receiver = Receiver(encode(p["context"]))
        self.packet = p
        self.sha = hashlib.sha256(wire).hexdigest()
        if self.receiver.format != "context" or not isinstance(p["relations"], list):
            raise ValueError("Context and relation array required")
        scope = p["context"]["catalog"]["scope"]
        seen = set()
        for r in p["relations"]:
            if set(r) != {"id", "speaker_id", "listener_id", "utterance_id", "process_id", "listener_process_id",
                          "observed_at_s", "valid_until_s", "evidence_id", "basis"}:
                raise ValueError("Invalid application relation fields")
            if any(not isinstance(r[k], str) or not r[k].strip() for k in r if k not in ("observed_at_s", "valid_until_s")):
                raise ValueError("Relation strings/evidence required")
            if r["id"] in seen or r["speaker_id"] == r["listener_id"] or any(r[k] not in scope["actors"] for k in ("speaker_id", "listener_id")):
                raise ValueError("Duplicate relation or invalid participants")
            seen.add(r["id"])
            if any(r[k] not in scope["processes"] for k in ("process_id", "listener_process_id")):
                raise ValueError("Process outside scope")
            if not number(r["observed_at_s"]) or not number(r["valid_until_s"]) or r["valid_until_s"] <= r["observed_at_s"]:
                raise ValueError("Invalid relation validity")
            # Evidence must refer to an already available observation in this Token.
            event = next((row["event"] for row in self.receiver.records if row["event"]["event_id"] == r["evidence_id"]), None)
            if event is None or event["observed_at_s"] > r["observed_at_s"]:
                raise ValueError("Missing/future relation evidence")

    def restore(self, speaker, listener, at, max_age=3.0):
        if not number(at) or not number(max_age) or max_age == 0:
            raise ValueError("Finite replay time and positive freshness required")
        receiver = self.receiver
        # A frame cannot use observations in a not-yet-issued context interval.
        width = self.packet["context"]["window_s"]
        cutoff = int(at / width) * width
        end = bisect.bisect_right(receiver.observed, cutoff) - 1
        seq = receiver.sequences[end] if end >= 0 else 0
        session = receiver.packet["metadata"]["session_id"]
        frame = dict(schema=VIEW, sessionId=session, sourceSha256=self.sha, speakerId=speaker, listenerId=listener,
                     at=at, sequence=seq, known=False, speaking=False, relevant=False, occlusionKnown=False,
                     occlusion=0.0, distanceKnown=False, distance=0.0, utteranceId="", processId="",
                     evidenceId="", validUntil=at, reason="missing-or-stale-information")
        candidates = [r for r in self.packet["relations"] if r["speaker_id"] == speaker and r["listener_id"] == listener
                      and r["observed_at_s"] <= cutoff and at < r["valid_until_s"]]
        if len(candidates) != 1:
            frame["reason"] = "missing-or-ambiguous-relation"
            return frame
        relation = candidates[0]
        def read(domain, subject, field):
            c = receiver.state_cell(seq, domain, subject, field)
            return c if c and c["status"] == "known" and c["observed_at_s"] <= at < c["observed_at_s"] + max_age else None
        utterance = relation["utterance_id"]
        speaking = read("audio", speaker + "/" + utterance, "speaking")
        target = read("process", relation["process_id"], "state")
        assigned = read("process", relation["listener_process_id"], "state")
        occlusion = read("spatial", "pair", "occlusion")
        distance = read("spatial", "pair", "distance_m")
        # The source AVSP contract has exactly one declared speaker/listener spatial pair.
        # This bridge export requests exactly one route; no cross-listener reuse is allowed.
        if occlusion:
            frame.update(occlusionKnown=True, occlusion=occlusion["value"])
        if distance:
            frame.update(distanceKnown=True, distance=distance["value"])
        if not all((speaking, target, assigned, occlusion)):
            return frame
        dependencies = receiver.packet["catalog"]["requires"]
        def depends(process, prerequisite, visited=None):
            visited = set() if visited is None else visited
            if process == prerequisite:
                return True
            if process in visited:
                return False
            visited.add(process)
            return any(left == process and depends(right, prerequisite, visited) for left, right in dependencies)
        relevant = depends(relation["listener_process_id"], relation["process_id"]) and assigned["value"] != "completed"
        expires = min(relation["valid_until_s"], *(c["observed_at_s"] + max_age for c in (speaking, target, assigned, occlusion)))
        frame.update(known=True, speaking=speaking["value"], relevant=relevant,
                     utteranceId=utterance, processId=relation["process_id"],
                     evidenceId="|".join([relation["id"], relation["evidence_id"]] + [c["evidence_id"] for c in (speaking, target, assigned, occlusion)]),
                     validUntil=expires, reason="restored-from-token")
        return frame


def export(input_path, output):
    source = load_json(Path(input_path).read_bytes())
    if set(source) != {"document", "catalog", "relations", "speaker_id", "listener_id", "sample_times_s", "max_age_s"}:
        raise ValueError("Invalid bridge source")
    routes = {(r["speaker_id"], r["listener_id"]) for r in source["relations"]}
    if routes != {(source["speaker_id"], source["listener_id"])}:
        raise ValueError("AVSP single pair cannot serve multiple audio routes")
    if source["sample_times_s"] != sorted(set(source["sample_times_s"])):
        raise ValueError("Replay sample times must strictly increase")
    start = time.perf_counter_ns()
    wire = generate(source["document"], source["catalog"], source["relations"])
    generated = time.perf_counter_ns()
    receiver = AudioReceiver(wire)  # genuine JSON encode/decode boundary
    decoded = time.perf_counter_ns()
    frames = [receiver.restore(source["speaker_id"], source["listener_id"], at, source["max_age_s"])
              for at in source["sample_times_s"]]
    restored = time.perf_counter_ns()
    replay = encode(dict(schema="scene-token-audio-replay/1", sessionId=source["document"]["session_id"],
                         sourceSha256=receiver.sha, speakerId=source["speaker_id"], listenerId=source["listener_id"], frames=frames))
    durations = []
    for _ in range(30):
        before = time.perf_counter_ns()
        check = AudioReceiver(wire)
        for at in source["sample_times_s"]:
            check.restore(source["speaker_id"], source["listener_id"], at, source["max_age_s"])
        durations.append((time.perf_counter_ns()-before)/1e6)
    report = dict(provenance="synthetic", source_sha256=receiver.sha, token_bytes=len(wire), view_bytes=len(replay),
                  generation_ms=(generated-start)/1e6, decode_ms=(decoded-generated)/1e6,
                  restore_all_ms=(restored-decoded)/1e6, decode_restore_median_ms=statistics.median(durations),
                  repeats=30, frame_count=len(frames), note="Local whole-session Python replay; no network or perceptual measurement")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for name in ("token.json", "replay.json", "report.json"):
        if (output / name).exists():
            raise ValueError("Refusing to overwrite existing bridge output")
    (output / "token.json").write_bytes(wire)
    (output / "replay.json").write_bytes(replay)
    (output / "report.json").write_bytes(encode(report))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("input")
    parser.add_argument("output")
    args = parser.parse_args()
    print(export(args.input, args.output))
