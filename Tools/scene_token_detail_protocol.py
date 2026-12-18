"""Small explicit request/response contract for Scene Token detail retrieval.

The receiver creates a request from a token identity. A sender-side archive
adapter answers it; the receiver accepts only a matching session/token/request.
This module is an offline protocol harness, not a network transport.
"""
from copy import deepcopy
from hashlib import sha256
import json

from scene_token_integrated import tagged, validate_integrated


ALLOWED_FIELDS = {"events", "evidence"}
ALLOWED_EVENT_FIELDS = {"event_id", "event_type", "part_id", "target_id", "action",
                        "time_s", "sequence", "reason", "position", "rotation"}


def _wire_bytes(value):
    return len(json.dumps(value, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("utf-8"))


def _request_id(payload):
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return sha256(_wire_bytes(payload).to_bytes(8, "big") + canonical).hexdigest()


def make_detail_request(token, fields=("events", "evidence"), query=None):
    validate_integrated(token)
    fields = sorted(set(fields))
    if not fields or set(fields) - ALLOWED_FIELDS:
        raise ValueError("unsupported or empty detail field request")
    identity = token["identity"]
    payload = {"schema": "scene-token-detail-request/1",
               "session_id": identity["session_id"],
               "token_id": identity["token_id"],
               "sequence": identity["sequence"],
               "fields": fields}
    if query is not None:
        if not isinstance(query, dict) or set(query) - {"event_type", "part_id", "target_id", "at_or_before_sequence", "after_sequence", "fields"}:
            raise ValueError("invalid detail query filter")
        selected = query.get("fields", [])
        if not isinstance(selected, list) or set(selected) - ALLOWED_EVENT_FIELDS:
            raise ValueError("unsupported detail query field")
        if not any(query.get(key) is not None for key in
                   ("event_type", "part_id", "target_id", "at_or_before_sequence", "after_sequence")):
            raise ValueError("detail query needs at least one event filter")
        for key in ("after_sequence", "at_or_before_sequence"):
            if key in query and (type(query[key]) is not int or query[key] < 0):
                raise ValueError(f"{key} must be a non-negative integer")
        if (query.get("after_sequence") is not None
                and query.get("at_or_before_sequence") is not None
                and query["after_sequence"] > query["at_or_before_sequence"]):
            raise ValueError("detail query sequence range is reversed")
        payload["query"] = {key: (sorted(set(value)) if key == "fields" else value)
                            for key, value in query.items()}
    payload["request_id"] = _request_id(payload)
    return payload


def fulfill_from_archive(request, archive):
    """Sender-side fixture adapter. `archive` is never passed to receiver logic."""
    if request.get("schema") != "scene-token-detail-request/1":
        raise ValueError("unsupported detail request")
    request_base = {key: value for key, value in request.items() if key != "request_id"}
    if request.get("request_id") != _request_id(request_base):
        raise ValueError("detail request integrity check failed")
    if not isinstance(archive, dict) or archive.get("session_id") != request.get("session_id"):
        raise ValueError("detail archive session mismatch")
    if type(request.get("sequence")) is not int or request["sequence"] > archive.get("sequence", -1):
        raise ValueError("detail request sequence is unavailable")
    if set(request.get("fields", [])) - ALLOWED_FIELDS:
        raise ValueError("unsupported requested detail field")
    values = {}
    source = archive["source"]
    if "events" in request["fields"]:
        events = deepcopy(source.get("scene", {}).get("events", []))
        query = request.get("query")
        if query:
            fields = query.get("fields", [])
            def matches(event):
                return ((query.get("event_type") is None or query["event_type"] in
                         (event.get("event_type"), event.get("kind")))
                        and (query.get("part_id") is None or query["part_id"] in
                             (event.get("part_id"), event.get("part")))
                        and (query.get("target_id") is None or event.get("target_id") == query["target_id"])
                        and (query.get("at_or_before_sequence") is None or
                             event.get("sequence", event.get("seq", query["at_or_before_sequence"]+1)) <= query["at_or_before_sequence"])
                        and (query.get("after_sequence") is None or
                             event.get("sequence", event.get("seq", -1)) > query["after_sequence"]))
            events = [{key: deepcopy(value) for key, value in event.items() if key in fields}
                      for event in events if matches(event)]
        values["events"] = events
    if "evidence" in request["fields"]:
        values["evidence"] = {"speech": deepcopy(source.get("speech"))}
    response = {"schema": "scene-token-detail-response/1",
            "session_id": request["session_id"], "token_id": request["token_id"],
            "sequence": request["sequence"], "request_id": request["request_id"],
            "fields": values}
    if "events" in request["fields"]:
        query = request.get("query", {})
        lower = query.get("after_sequence", 0)
        upper = query.get("at_or_before_sequence", request["sequence"])
        complete_through = archive.get("complete_through_sequence", archive.get("sequence", -1))
        earliest = archive.get("earliest_sequence", 1)
        history_complete = archive.get("history_complete", False)
        response["coverage"] = {
            "after_sequence": lower,
            "through_sequence": upper,
            "filter": {key:deepcopy(value) for key,value in query.items()
                       if key not in ("after_sequence", "at_or_before_sequence", "fields")},
            "complete": bool(history_complete and earliest <= lower + 1
                              and complete_through >= upper
                              and upper <= archive.get("sequence", -1)),
        }
    return response


def apply_detail_response(token, request, response):
    """Apply a matching response, preserving event/evidence as observed details."""
    validate_integrated(token)
    identity = token["identity"]
    expected = ("scene-token-detail-response/1", identity["session_id"],
                identity["token_id"], identity["sequence"], request.get("request_id"))
    actual = (response.get("schema"), response.get("session_id"), response.get("token_id"),
              response.get("sequence"), response.get("request_id"))
    if actual != expected:
        raise ValueError("detail response does not match the outstanding request")
    request_base = {key: value for key, value in request.items() if key != "request_id"}
    if request.get("request_id") != _request_id(request_base):
        raise ValueError("detail request integrity check failed")
    if request.get("session_id") != identity["session_id"] or request.get("token_id") != identity["token_id"]:
        raise ValueError("detail request does not match this token")
    requested = set(request.get("fields", []))
    returned = set(response.get("fields", {}))
    if not requested or requested - ALLOWED_FIELDS or returned != requested:
        raise ValueError("detail response fields do not match the request")
    coverage = response.get("coverage")
    if "events" in requested:
        if (not isinstance(coverage, dict) or set(coverage) !=
                {"after_sequence", "through_sequence", "filter", "complete"}
                or type(coverage["after_sequence"]) is not int
                or type(coverage["through_sequence"]) is not int
                or not isinstance(coverage["filter"], dict)
                or type(coverage["complete"]) is not bool
                or coverage["after_sequence"] < 0
                or coverage["through_sequence"] < coverage["after_sequence"]):
            raise ValueError("detail response is missing valid event coverage")
        if coverage["after_sequence"] != request.get("query", {}).get("after_sequence", 0):
            raise ValueError("detail response coverage does not match requested range")
        if coverage["through_sequence"] != request.get("query", {}).get(
                "at_or_before_sequence", request["sequence"]):
            raise ValueError("detail response coverage does not match requested range")
        expected_filter = {key:value for key,value in request.get("query", {}).items()
                           if key not in ("after_sequence", "at_or_before_sequence", "fields")}
        if coverage["filter"] != expected_filter:
            raise ValueError("detail response coverage does not match requested filter")
    result = deepcopy(token)
    for field in sorted(returned):
        result["layers"]["on_demand_detail"][field] = tagged(response["fields"][field])
    if "events" in requested:
        result["extensions"]["detail_coverage"] = deepcopy(coverage)
        result["extensions"]["detail_query"] = deepcopy(request.get("query", {}))
    return validate_integrated(result)


def wire_bytes(value):
    return _wire_bytes(value)
