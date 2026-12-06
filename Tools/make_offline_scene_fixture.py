"""Write a deterministic synthetic trace; never generate evaluation answers."""
import argparse
import json
from pathlib import Path
from offline_scene_token import SCHEMA, validate


def fixture():
    rows = [
        ("process", {"process_id": "assembly", "state": "not_started", "progress": 0, "evidence_id": "scenario-step-1"}),
        ("audio", {"speaker_id": "novice", "utterance_id": "u1", "speaking": True, "event": "start"}),
        ("spatial", {"source_position_m": [0, 0, 2], "listener_position_m": [0, 0, 0], "distance_m": 2, "direction_listener": [0, 0, 1], "occlusion": 0}),
        ("audio", {"speaker_id": "novice", "utterance_id": "u1", "speaking": False, "event": "end"}),
        ("process", {"process_id": "assembly", "state": "started", "evidence_id": "scenario-step-5"}),
        ("operation", {"actor_id": "novice", "object_id": "leg", "target_id": None, "event": "grab"}),
        ("operation", {"actor_id": "novice", "object_id": "leg", "event": "move", "position_m": [0, 0, 1]}),
        ("operation", {"actor_id": "novice", "object_id": "leg", "target_id": "body", "event": "attach"}),
        ("operation", {"actor_id": "novice", "object_id": "leg", "event": "release"}),
        ("process", {"process_id": "assembly", "state": "completed", "progress": 1, "evidence_id": "scenario-step-10"}),
        ("spatial", {"occlusion": None}),
    ]
    doc = {"schema": SCHEMA, "provenance": "synthetic", "session_id": "synthetic-assembly-01",
           "clock_id": "synthetic-monotonic-01", "coordinate_frame": "unity_world_m_listener_local_direction",
           "events": [{"event_id": "e"+str(i), "sequence": i, "occurred_at_s": i,
                       "observed_at_s": i+.01, "domain": domain, "facts": facts}
                      for i, (domain, facts) in enumerate(rows, 1)]}
    return validate(doc)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(fixture(), f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
