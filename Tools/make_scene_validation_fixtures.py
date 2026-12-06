"""Generate authored observation scenarios only. Never import or create truth."""
import argparse
from pathlib import Path
from offline_scene_token import EXTENDED_SCHEMA, encode, validate


def scenarios():
    def op(event, obj="leg", target=None):
        return ("operation", {"event": event, "object_id": obj, "actor_id": "novice", "target_id": target})
    def proc(state, progress=0):
        return ("process", {"process_id": "assembly", "state": state, "progress": progress})
    definitions = {
        "failed-retry": [op("grab_failed"), op("grab"), op("attach", target="body"), op("release"), proc("completed", 1)],
        "wrong-part": [op("grab", "motor"), op("release", "motor"), op("grab"),
                       op("attach", target="wrong-hub"), op("detach"), op("attach", target="body"), proc("completed", 1)],
        "rework": [op("grab"), op("attach", target="body"), proc("completed", 1), op("detach"),
                   proc("started"), op("grab"), op("attach", target="body"), proc("completed", 1)],
        "interrupt-resume": [op("grab"), proc("paused"), op("release"), proc("started"),
                             op("grab"), op("attach", target="body"), proc("completed", 1)],
        # An attempted grab is NOT in the available observations. No truth is consulted here.
        "unobserved-failure": [proc("paused"), ("audio", {"speaker_id": "novice", "utterance_id": "u1",
                                                            "event": "snapshot", "speaking": False})],
    }
    result = {}
    for name, tail in definitions.items():
        rows = [proc("started"), ("audio", {"speaker_id": "novice", "utterance_id": "u1", "event": "start", "speaking": True}),
                ("spatial", {"distance_m": 2, "direction_listener": [0, 0, 1], "occlusion": 0}),
                ("audio", {"speaker_id": "novice", "utterance_id": "u1", "event": "end", "speaking": False})] + tail
        document = {"schema": EXTENDED_SCHEMA, "provenance": "synthetic", "session_id": name,
                    "clock_id": "synthetic-"+name, "coordinate_frame": "unity_world_m_listener_local_direction",
                    "events": [{"event_id": "e"+str(i), "sequence": i, "domain": domain, "facts": facts,
                                "occurred_at_s": i, "observed_at_s": i+.01}
                               for i, (domain, facts) in enumerate(rows, 1)]}
        result[name] = validate(document)
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    # Refuse existing directory so previous observations/annotations cannot be replaced.
    args.output.mkdir(parents=True, exist_ok=False)
    for name, document in scenarios().items():
        (args.output / (name+"-observations.json")).write_bytes(encode(document))
