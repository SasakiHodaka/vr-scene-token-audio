"""Predict eligible next phases from a received snapshot and declared workflow."""


def forecast(receiver):
    if not receiver.ready:
        return {"status": "unavailable", "reason": "observation_gap", "phases": []}
    snapshot = receiver.snapshot
    phases = snapshot["process_states"]
    if not snapshot["catalog_complete"]:
        return {"status": "unavailable", "reason": "workflow_not_declared_complete", "phases": []}
    results = []
    for phase_id, phase in sorted(phases.items()):
        if phase["value"] != "not_started":
            continue
        relationships = [relation for relation in snapshot["relations"].values()
                         if relation["kind"] == "requires" and relation["source"] == phase_id]
        current = [relation for relation in relationships if not relation["retracted"]]
        prerequisites = [relation["target"] for relation in current]
        evidence = {phase["evidence_id"], *(relation["evidence_id"] for relation in relationships)}
        observed = [phases[required] for required in prerequisites if required in phases]
        evidence.update(state["evidence_id"] for state in observed)
        stale = any(relation.get("valid_until_s") is not None and receiver.at >= relation["valid_until_s"]
                    for relation in current)
        if stale or len(observed) != len(prerequisites) or not evidence <= receiver.evidence.keys():
            status = "unavailable"
        elif any(state["value"] is None for state in observed):
            status = "unavailable"
        elif any(state["value"] != "completed" for state in observed):
            status = "blocked"
        else:
            status = "eligible_candidate"
        results.append({"phase_id": phase_id, "status": status,
                        "prerequisite_ids": prerequisites, "evidence_ids": sorted(evidence)})
    return {"status": "evaluated", "catalog_version": snapshot["catalog_version"], "phases": results}
