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
        part_relations = [relation for relation in snapshot["relations"].values()
                          if relation["kind"] == "uses_part" and relation["source"] == phase_id
                          and not relation["retracted"]
                          and (relation.get("valid_until_s") is None
                               or receiver.at < relation["valid_until_s"])]
        required_parts = sorted({relation["target"] for relation in part_relations})
        evidence.update(relation["evidence_id"] for relation in part_relations)
        part_readiness = {}
        missing_parts = []
        for part_id in required_parts:
            attachment = receiver.query({"kind": "state", "domain": "attachment",
                                         "entity": part_id, "field": "connection"})
            evidence.update(attachment["evidence_ids"])
            if attachment["status"] != "known":
                part_readiness[part_id] = "unknown"
            elif attachment["value"].get("attached") is True:
                part_readiness[part_id] = "attached"
            elif attachment["value"].get("attached") is False:
                part_readiness[part_id] = "not_attached"
                missing_parts.append(part_id)
            else:
                part_readiness[part_id] = "unknown"
        expiries = [relation["valid_until_s"] for relation in current
                    if relation.get("valid_until_s") is not None]
        results.append({"phase_id": phase_id, "status": status,
                        "prediction_type": "definition_derived_eligibility",
                        "is_observed_fact": False,
                        "required_part_ids": required_parts, "part_readiness": part_readiness,
                        "missing_part_ids": missing_parts,
                        "prerequisite_ids": prerequisites, "evidence_ids": sorted(evidence),
                        "uncertainty": "conditional_on_complete_observations_and_current_workflow_definition",
                        "as_of_sequence": snapshot["last_sequence"], "as_of_s": receiver.at,
                        "valid_through_sequence": snapshot["last_sequence"],
                        "invalidated_by": ["relevant_process_state_change", "workflow_definition_change",
                                           "observation_gap"],
                        "valid_until_s": min(expiries) if expiries else None})
    return {"status": "evaluated", "catalog_version": snapshot["catalog_version"],
            "basis": "declared_workflow_dependencies_and_observed_process_states",
            "as_of_sequence": snapshot["last_sequence"], "as_of_s": receiver.at,
            "behavioral_prediction": False, "phases": results}
