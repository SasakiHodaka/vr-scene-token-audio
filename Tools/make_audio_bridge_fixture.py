"""Author-declared synthetic application relations, separate from test expectations."""
from pathlib import Path
from offline_scene_token import encode


def fixture():
    rows = [
        (0, "process", {"process_id": "motors", "state": "completed"}),
        (0, "process", {"process_id": "wiring", "state": "started"}),
        (1, "spatial", {"distance_m": 6, "direction_listener": [0, 0, 1], "occlusion": 1}),
        (1, "audio", {"speaker_id": "A", "utterance_id": "u1", "speaking": True, "event": "start"}),
        (2, "audio", {"speaker_id": "A", "utterance_id": "u1", "speaking": False, "event": "end"}),
        (3, "audio", {"speaker_id": "A", "utterance_id": "u1", "speaking": True, "event": "snapshot"}),
        (3, "spatial", {"occlusion": None}),
        (4, "process", {"process_id": "motors", "state": "completed"}),
        (4, "process", {"process_id": "wiring", "state": "started"}),
        (4, "spatial", {"distance_m": 6, "occlusion": 1}),
        (4, "audio", {"speaker_id": "A", "utterance_id": "u1", "speaking": True, "event": "snapshot"}),
    ]
    return {"document": {"schema": "scene-token-avsp/1.1", "session_id": "audio-bridge-synthetic",
            "clock_id": "synthetic-clock", "coordinate_frame": "unity_world_m_listener_local_direction", "provenance": "synthetic",
            "events": [dict(event_id="e"+str(i), sequence=i, occurred_at_s=t, observed_at_s=t, domain=d, facts=f)
                       for i, (t, d, f) in enumerate(rows, 1)]},
            "catalog": {"version": "audio-demo/1", "provenance": "synthetic", "basis": "Author-declared synthetic workflow, not expert reviewed",
                        "scope": {"actors": ["A", "B"], "objects": [], "processes": ["motors", "wiring"], "spatial_pairs": ["pair"]},
                        "object_process": {}, "requires": [["wiring", "motors"]]},
            "relations": [{"id": "relation-u1-B", "speaker_id": "A", "listener_id": "B", "utterance_id": "u1",
                           "process_id": "motors", "listener_process_id": "wiring", "observed_at_s": 1,
                           "valid_until_s": 6, "evidence_id": "e4",
                           "basis": "Author explicitly declares u1 refers to motors and B is assigned wiring; not inferred from e4"}],
            "speaker_id": "A", "listener_id": "B", "sample_times_s": [0, 1, 2, 3, 4, 5, 6, 7], "max_age_s": 3.0}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("output")
    args = parser.parse_args()
    path = Path(args.output)
    if path.exists():
        raise ValueError("Refusing to overwrite fixture")
    path.write_bytes(encode(fixture()))
