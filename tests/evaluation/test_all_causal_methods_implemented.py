from fire_agent_demo.runtime.stages.decision.escp import run_escp
from fire_agent_demo.runtime.stages.decision.escp.action_support import rebind_action_supports
from fire_agent_demo.control_planes.evaluation.escp.methods import CAUSAL_ABLATIONS, IMPLEMENTED_CAUSAL_RUNNERS


def registry(evidence):
    return {"evidence": evidence, "evidence_ids": [item["evidence_id"] for item in evidence], "rules": [], "rule_ids": [], "states": [], "state_ids": [], "triples": [], "triple_ids": [], "incident_facts": []}


def test_all_42_causal_methods_are_registered_with_no_unimplemented_entries():
    assert len(CAUSAL_ABLATIONS) == 42
    assert set(CAUSAL_ABLATIONS) == set(IMPLEMENTED_CAUSAL_RUNNERS)


def test_no_review_filter_changes_real_binding_but_hard_rejected_assets_stay_excluded():
    action = {"action_id": "ACT_POWER", "required_evidence_topics": ["power"]}
    rows = [
        {"evidence_id": "PENDING", "supports": ["ACT_POWER"], "review_status": "pending", "provenance": "x"},
        {"evidence_id": "POISONED", "supports": ["ACT_POWER"], "review_status": "poisoned", "provenance": "x"},
    ]
    normal = rebind_action_supports([action], registry(rows), {"hazard": "power"}, ["electrical_risk"], False)["action_catalog"][0]
    ablated = rebind_action_supports([action], registry(rows), {"hazard": "power"}, ["electrical_risk"], False, disabled_components={"no_review_status_filter"})["action_catalog"][0]
    assert normal["supporting_evidence_chunk_ids"] == []
    assert ablated["supporting_evidence_chunk_ids"] == ["PENDING"]
    assert "POISONED" not in ablated["supporting_evidence_chunk_ids"]


def test_no_source_authority_is_distinct_from_no_authority_weighting_and_changes_order():
    action = {"action_id": "ACT_POWER", "required_evidence_topics": ["power"]}
    rows = [
        {"evidence_id": "A_LOW", "supports": ["ACT_POWER"], "review_status": "reviewed", "provenance": "x", "authority_score": 0.1},
        {"evidence_id": "Z_HIGH", "supports": ["ACT_POWER"], "review_status": "reviewed", "provenance": "x", "authority_score": 1.0},
    ]
    normal = rebind_action_supports([action], registry(rows), {"hazard": "power"}, ["electrical_risk"], False)["action_catalog"][0]
    no_weight = rebind_action_supports([action], registry(rows), {"hazard": "power"}, ["electrical_risk"], False, disabled_components={"no_authority_weighting"})["action_catalog"][0]
    no_source = rebind_action_supports([action], registry(rows), {"hazard": "power"}, ["electrical_risk"], False, disabled_components={"no_source_authority"})["action_catalog"][0]
    assert normal["supporting_evidence_chunk_ids"][0] == "Z_HIGH"
    assert {item["authority_score"] for item in no_weight["support_bindings"]} == {0.1, 1.0}
    assert {item["authority_score"] for item in no_source["support_bindings"]} == {0.5}
    assert no_source["supporting_evidence_chunk_ids"][0] == "A_LOW"


def test_unconstrained_selection_uses_brain_candidates_but_retains_fail_closed_verifier():
    outside = {"action_id": "ACT_OUTSIDE", "required_evidence_topics": ["outside"], "supporting_evidence_chunk_ids": ["E"]}
    agent = {
        "action_catalog": [{"action_id": "ACT_SAFE"}],
        "candidate_actions": [outside],
        "decision_envelope": {"mandatory_actions": [], "forbidden_action_ids": [], "mandatory_blocked_actions": [], "mandatory_confirmation_ids": []},
    }
    reg = registry([{"evidence_id": "E", "supports": ["ACT_OUTSIDE"], "topics": ["outside"], "review_status": "reviewed", "provenance": "x"}])
    result = run_escp(incident={"incident_type": "fire"}, risk_assessment={"all_risk_signals": []}, agent_output=agent, evidence_registry=reg, disabled_components={"unconstrained_llm_selection"})
    assert result["unsafe_offline_ablation"] is True
    assert result["component_execution_trace"]["action_catalog_enforcement"]["call_count"] == 0
    assert result["component_execution_trace"]["constrained_selection"]["call_count"] == 0
    assert result["real_world_execution_allowed"] is False


def test_new_ablation_switch_fingerprints_are_distinct():
    import hashlib, json

    fingerprints = {
        method: hashlib.sha256(json.dumps({"method": method, "switches": sorted(IMPLEMENTED_CAUSAL_RUNNERS[method][1])}, sort_keys=True).encode()).hexdigest()
        for method in ("no_review_status_filter", "no_source_authority", "unconstrained_llm_selection")
    }
    assert len(set(fingerprints.values())) == 3
