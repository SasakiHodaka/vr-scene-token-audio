"""Build a compact offline Scene Token replay while retaining the original evidence."""
import argparse
from collections import Counter
from hashlib import sha256
from math import ceil
from pathlib import Path

from scene_token_experiment import audio_diagnostics, write
from unity_observation_pipeline import encode, produce, read_observations


def compact_observations(records):
    # Keep the latest measured position per entity before every semantic event
    # and at each one-second Token boundary. Never interpolate positions.
    selected = []
    poses = {}
    boundary = None
    for row in records:
        at = ceil(row["observed_at_s"])
        if at != boundary or row["kind"] != "pose":
            selected.extend(sorted(poses.values(), key=lambda pose: pose["sequence"]))
            poses.clear()
        boundary = at
        if row["kind"] == "pose":
            poses[row["actor_id"], row["object_id"]] = row
        else:
            selected.append(row)
    selected.extend(sorted(poses.values(), key=lambda pose: pose["sequence"]))
    return [{**row, "sequence": index} for index, row in enumerate(selected, 1)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    source = args.observations
    records = read_observations(source)
    if records[-1]["kind"] != "session_end":
        parser.error("Use a closed capture")
    compact = compact_observations(records)
    original = produce(records, {})
    packet = produce(compact, {})
    assert len(packet["tokens"]) == len(original["tokens"])
    for full, reduced in zip(original["tokens"], packet["tokens"]):
        # Snapshot cells contain the timing, value and evidence ID of the latest observation.
        for field in ("state_end", "process_states", "relations"):
            if full["snapshot"][field] != reduced["snapshot"][field]:
                raise ValueError(f"Snapshot changed at {full['at_s']} s: {field}")
    original_events = [row for row in records if row["kind"] != "pose"]
    retained_events = [row for row in compact if row["kind"] != "pose"]
    assert [{k: v for k, v in row.items() if k != "sequence"} for row in original_events] == [
        {k: v for k, v in row.items() if k != "sequence"} for row in retained_events]
    audio = audio_diagnostics(source.parent, compact, packet)
    markers = {(row["actor_id"], row["utterance_id"], row["action"]): row
               for row in compact if row["kind"] == "speech"}
    for entry in audio["utterances"]:
        identity = (entry["actor_id"], entry["utterance_id"])
        entry["markers"] = {edge: {"event_id": row["event_id"],
                                  "observed_at_s": row["observed_at_s"],
                                  "audio_at_s": row["audio_at_s"] if row["source"] == "microphone_vad" else None}
                            for edge in ("start", "end") if (row := markers.get((*identity, edge)))}
        for clip in entry["clips"]:
            wav = source.parent / "speech-audio" / clip["file"]
            if wav.is_file():
                clip["relative_to_source"] = f"speech-audio/{wav.name}"
                clip["sha256"] = sha256(wav.read_bytes()).hexdigest()
                clip["time_alignment"] = ("manual_marker_only" if entry["source"] == "manual_speech_marker"
                                          else "see_observation_audio_clock")
    packet["metadata"]["offline_capture"] = {
        "pose_policy": "latest_per_entity_at_token_boundaries_and_before_non_pose_events",
        "source_event_ids_preserved": True, "sequences_reindexed": True,
        "audio_references": audio["utterances"],
    }
    wire = encode(packet)
    args.output.mkdir(parents=True)
    (args.output / "scene-token.json").write_bytes(wire)
    write(args.output / "report.json", {
        "source": str(source.resolve()), "source_sha256": sha256(source.read_bytes()).hexdigest(),
        "original_counts": dict(Counter(row["kind"] for row in records)),
        "retained_counts": dict(Counter(row["kind"] for row in compact)),
        "original_token_bytes": len(encode(original)), "compact_token_bytes": len(wire),
        "token_sha256": sha256(wire).hexdigest(), "tokens": len(packet["tokens"]),
        "verified_snapshot_fields": ["state_end", "process_states", "relations"],
        "audio": audio,
    })


if __name__ == "__main__":
    main()
