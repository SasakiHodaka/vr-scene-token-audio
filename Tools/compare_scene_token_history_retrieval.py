"""Offline comparison of history retrieval at an unchanged Scene Token boundary."""

import argparse
from pathlib import Path
from time import perf_counter_ns

from scene_token_composition_view import project
from scene_token_projection_increment import extend
from scene_token_world_state import project_world_request
from unity_observation_pipeline import deliver, encode, load_json, produce, read_observations


def world_roots(answer):
    roots = set(answer.get("evidence_ids", ()))
    for phase in answer.get("phases", ()):
        roots.update(phase["evidence_ids"])
    return roots


def scope_relation(event, snapshot, boundary, utterance):
    latest = snapshot["relations"].get(event["relation_id"])
    status = "historical"
    expiry = None
    if latest and latest["evidence_id"] == event["event_id"]:
        expiry = latest.get("valid_until_s")
        if latest["retracted"]:
            status = "retracted"
        elif expiry is not None and boundary >= expiry:
            status = "expired"
        else:
            status = "active"
    subject = event.get("subject_id", latest.get("source") if latest else None)
    kind = event.get("relation_kind", latest.get("kind") if latest else None)
    return {"event_id": event["event_id"], "relation_id": event["relation_id"], "relation_kind": kind,
            "subject_id": subject, "observed_at_s": event["observed_at_s"], "valid_until_s": expiry,
            "status_at_boundary": status,
            "current_utterance_relation": bool(not snapshot.get("observation_gap") and utterance
                                               and subject == utterance and status == "active"
                                               and kind in {"refers_to", "refers_to_part"})}


def compare_request(packet, request, seconds, count):
    boundary, query = request["at_s"], request["query"]
    full = deliver(packet, "F", boundary)
    base = project(full, set())
    events = sorted((event for frame in full["tokens"] for event in frame["events"]),
                    key=lambda event: event["sequence"])
    event_ids = {event["event_id"] for event in events}
    snapshot = full["tokens"][-1]["snapshot"]
    reference = set(request["required_ids"])
    if not reference <= event_ids:
        raise ValueError("Reference contains an observation outside the query boundary")

    def measure(name, select):
        start = perf_counter_ns()
        chosen = select()
        expanded = {**base, "tokens": [
            {**previous, "events": [event for event in frame["events"] if event["event_id"] in chosen]}
            for previous, frame in zip(base["tokens"], full["tokens"], strict=True)
        ]}
        wire, restored = extend(base, expanded)
        received = [event for frame in restored["tokens"] for event in frame["events"]]
        carried = {event["event_id"] for event in received}
        if restored != expanded or carried != chosen:
            raise ValueError("Historical observations changed during delivery")
        return {"mode": name, "observations": len(received), "retained_ids": sorted(reference & carried),
                "missing_ids": sorted(reference - carried), "base_bytes": len(encode(base)),
                "increment_bytes": len(wire), "cumulative_bytes": len(encode(base)) + len(wire),
                "elapsed_ns": perf_counter_ns() - start,
                "relation_scope": [scope_relation(event, snapshot, boundary, query.get("speech")) for event in received
                                   if event["kind"] == "relation"]}

    world = {}

    def from_world():
        world.update(project_world_request(packet, boundary, query)["answer"])
        return world_roots(world) & event_ids

    rows = [measure("fixed_time", lambda: {event["event_id"] for event in events
                                           if event["observed_at_s"] >= boundary - seconds}),
            measure("fixed_count", lambda: {event["event_id"] for event in events[-count:]})]
    if query.get("object"):
        rows.append(measure("object_history", lambda: {event["event_id"] for event in events
                                                       if event.get("object_id") == query["object"]}))
    if query["kind"] == "reattachments":
        rows.append(measure("attachment_events", lambda: {event["event_id"] for event in events
                                                           if event["kind"] == "operation"
                                                           and event["action"] in {"attach", "detach"}}))
    rows.append(measure("world_query", from_world))
    return {"id": request["id"], "at_s": boundary, "query": query, "reference_count": len(reference),
            "observation_gap": snapshot["observation_gap"],
            "world_result_for_audit": world, "comparisons": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("observations", "requests", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--seconds", type=float, default=1)
    parser.add_argument("--count", type=int, default=2)
    args = parser.parse_args()
    if args.count < 1 or not 0 <= args.seconds < float("inf"):
        parser.error("Use a positive count and finite nonnegative history duration")
    config = load_json(args.config.read_bytes()) if args.config else {}
    packet = produce(read_observations(args.observations), config)
    cases = [compare_request(packet, request, args.seconds, args.count)
             for request in load_json(args.requests.read_bytes())]
    with args.output.open("xb") as stream:
        stream.write(encode({"scope": "offline evidence retrieval; synthetic or archived source", "seconds": args.seconds,
                             "count": args.count, "cases": cases}))


if __name__ == "__main__":
    main()
