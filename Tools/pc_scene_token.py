"""Explicit views of the existing PC support token, without changing its wire format."""
from copy import deepcopy


# A whitelist prevents new model output from silently becoming an observation.
OBSERVATION_FIELDS = ("session_id", "clock_id", "coordinate_frame", "sequence",
                      "version", "at_s", "event", "interval", "previous", "scene",
                      "valid", "tracking", "attachments", "rotation", "speech", "changes", "f2")


def observation_view(token):
    """Return only observation-derived fields, isolated from the input object."""
    if token.get("schema") != "pc-support/1":
        raise ValueError("Unsupported PC support token")
    return {key: deepcopy(token[key]) for key in OBSERVATION_FIELDS if key in token}


def scene_token_view(token):
    """Provide a versioned common interface with a separate reference prediction."""
    observed = observation_view(token)
    return {"schema": "pc-scene-token-view/1", "observation": observed,
            "inference": {"forecast": deepcopy(token.get("forecast"))}}
