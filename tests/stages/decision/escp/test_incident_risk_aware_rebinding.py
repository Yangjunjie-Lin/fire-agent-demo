from copy import deepcopy

from fire_agent_demo.runtime.stages.decision.escp.action_support import rebind_action_supports


def registry(evidence, states=None):
    return {
        "evidence": evidence,
        "evidence_ids": [item["evidence_id"] for item in evidence],
        "rules": [], "rule_ids": [], "states": states or [],
        "state_ids": [item["state_id"] for item in states or []],
        "triples": [], "triple_ids": [], "incident_facts": [],
    }


def candidates():
    return [
        {"evidence_id": "POWER", "text": "incident response electrical power isolation procedure", "risk_signals": ["electrical_risk"], "review_status": "reviewed", "provenance": "official", "authority_score": 0.8},
        {"evidence_id": "RESCUE", "text": "incident response search rescue and evacuation for trapped occupants", "risk_signals": ["trapped_people"], "review_status": "reviewed", "provenance": "official", "authority_score": 0.8},
    ]


def test_same_registry_different_incident_changes_binding_order():
    action = {"action_id": "ACT_RESPONSE", "description": "prepare incident response"}
    power = rebind_action_supports([action], registry(candidates()), {"description": "electrical power hazard"}, [], False)["action_catalog"][0]
    rescue = rebind_action_supports([action], registry(candidates()), {"description": "trapped occupants require rescue"}, [], False)["action_catalog"][0]
    assert power["supporting_evidence_chunk_ids"][0] == "POWER"
    assert rescue["supporting_evidence_chunk_ids"][0] == "RESCUE"


def test_same_incident_different_risk_signals_changes_binding_order():
    action = {"action_id": "ACT_RESPONSE", "description": "prepare incident response"}
    electrical = rebind_action_supports([action], registry(candidates()), {"incident_type": "fire"}, ["electrical_risk"], False)["action_catalog"][0]
    trapped = rebind_action_supports([action], registry(candidates()), {"incident_type": "fire"}, ["trapped_people"], False)["action_catalog"][0]
    assert electrical["supporting_evidence_chunk_ids"][0] == "POWER"
    assert trapped["supporting_evidence_chunk_ids"][0] == "RESCUE"


def test_generic_fire_smoke_does_not_support_specialized_critical_action():
    action = {"action_id": "ACT_POWER_ISOLATE", "critical": True, "required_evidence_topics": ["power_isolation"], "preconditions": [{"entity_id": "power", "expected_status": "off"}]}
    generic = {"evidence_id": "GENERIC", "text": "general fire smoke safety", "topics": ["fire"], "review_status": "reviewed", "provenance": "x"}
    rebound = rebind_action_supports([action], registry([generic]), {"incident_type": "fire"}, ["smoke_detected"], False)["action_catalog"][0]
    assert rebound["supporting_evidence_chunk_ids"] == []
    assert rebound["fallback_used"] is False


def test_stale_is_removed_contradiction_is_separate_and_round_diff_is_exact():
    action = {"action_id": "ACT_POWER", "supporting_evidence_chunk_ids": ["OLD"], "supporting_state_ids": ["STALE"], "required_evidence_topics": ["power"]}
    evidence = [
        {"evidence_id": "NEW", "topics": ["power"], "supports": ["ACT_POWER"], "review_status": "reviewed", "provenance": "x"},
        {"evidence_id": "CONTRA", "contradicts": ["ACT_POWER"], "review_status": "reviewed", "provenance": "x"},
    ]
    states = [{"state_id": "STALE", "entity_id": "power", "status": "off", "is_stale": True, "supports": ["ACT_POWER"], "review_status": "verified"}]
    reg = registry(evidence, states)
    first = rebind_action_supports([action], reg, {"description": "power hazard"}, ["electrical_risk"], False)
    rebound = first["action_catalog"][0]
    assert rebound["supporting_evidence_chunk_ids"] == ["NEW"]
    assert rebound["supporting_state_ids"] == []
    assert {item["support_id"] for item in rebound["conflict_supports"]} >= {"CONTRA", "STALE"}
    diff = first["binding_diffs"][0]
    assert diff["added"]["supporting_evidence_chunk_ids"] == ["NEW"]
    assert set(diff["removed"]["supporting_evidence_chunk_ids"]) == {"OLD"}
    assert diff["removed"]["supporting_state_ids"] == ["STALE"]
    second = rebind_action_supports(first["action_catalog"], reg, {"description": "power hazard"}, ["electrical_risk"], False)
    assert second["binding_round"] == 2
    assert second["binding_diffs"][0]["added"]["supporting_evidence_chunk_ids"] == []
    assert second["binding_diffs"][0]["removed"]["supporting_evidence_chunk_ids"] == []


def test_new_action_specific_evidence_changes_top_support_without_global_top_three():
    action = {"action_id": "ACT_ROUTE", "description": "confirm evacuation route", "required_evidence_topics": ["evacuation_route"]}
    initial = registry([{"evidence_id": "WEAK", "text": "route mentioned", "review_status": "reviewed", "provenance": "x"}])
    first = rebind_action_supports([action], initial, {"description": "blocked route"}, ["route_status_blocked"], False)["action_catalog"][0]
    refreshed = registry(candidates() + [{"evidence_id": "ROUTE", "topics": ["evacuation_route"], "supports": ["ACT_ROUTE"], "review_status": "reviewed", "provenance": "official"}])
    second = rebind_action_supports([action], refreshed, {"description": "blocked route"}, ["route_status_blocked"], False)["action_catalog"][0]
    assert second["supporting_evidence_chunk_ids"][0] == "ROUTE"
    assert first["supporting_evidence_chunk_ids"] != second["supporting_evidence_chunk_ids"]
