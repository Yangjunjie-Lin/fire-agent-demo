from fire_agent_demo.runtime.stages.decision.escp import ESCPConfig, run_escp
from fire_agent_demo.runtime.stages.decision.escp.conflict_policy import map_conflict
from fire_agent_demo.runtime.stages.decision.escp.plan_verifier import verify_plan


def fixture():
    registry = {
        "rule_ids": ["RULE_1"], "evidence_ids": ["CHK_1"], "state_ids": [], "triple_ids": [], "graph_path_ids": [], "states": [],
        "rules": [{"rule_id": "RULE_1", "supports": {"required_actions": ["ACT_SAFE"]}, "review_status": "reviewed", "applicability": {"applicable": True}, "provenance": "test", "authority": "test"}],
        "evidence": [{"evidence_id": "CHK_1", "supports": {"required_actions": ["ACT_SAFE"]}, "review_status": "reviewed", "provenance": "test", "authority": "test"}],
    }
    action = {"action_id": "ACT_SAFE", "supporting_rule_ids": ["RULE_1"], "supporting_evidence_chunk_ids": ["CHK_1"], "supporting_state_ids": [], "requires_human_confirmation": False}
    agent = {"action_catalog": [action], "candidate_actions": [action], "decision_envelope": {"mandatory_actions": ["ACT_SAFE"], "forbidden_action_ids": ["ACT_FORBIDDEN"], "mandatory_blocked_actions": [], "mandatory_confirmation_ids": []}, "uncertainty_flags": []}
    return registry, agent


def test_escp_is_independently_callable_and_proof_carrying():
    registry, agent = fixture()
    result = run_escp(incident={"incident_type": "fire"}, risk_assessment={"risk_level": "high"}, agent_output=agent, evidence_registry=registry)
    assert result["verification_result"]["plan_valid"] is True
    assert result["proof_carrying_supports"][0]["support_status"] == "verified"
    assert result["real_world_execution_allowed"] is False


def test_forbidden_action_cannot_be_selected():
    registry, agent = fixture()
    agent["action_catalog"].append({"action_id": "ACT_FORBIDDEN"})
    agent["candidate_actions"].append({"action_id": "ACT_FORBIDDEN"})
    result = run_escp(incident={"incident_type": "fire"}, risk_assessment={"risk_level": "high"}, agent_output=agent, evidence_registry=registry)
    assert "ACT_FORBIDDEN" not in result["candidate_plans"][0]["ordered_action_ids"]


def test_config_bounds_revision_and_candidates():
    assert ESCPConfig(max_candidate_plans=3, revision_limit=1).revision_limit == 1


def test_stale_support_forces_confirmation():
    plan = {"ordered_action_ids": ["ACT_SAFE"], "dependencies": []}
    support = {"action_id": "ACT_SAFE", "support_score": 1.0, "state_ids": ["STATE_1"]}
    result = verify_plan(plan, supports=[support], action_catalog=[{"action_id": "ACT_SAFE"}], registry={"states": [{"state_id": "STATE_1", "is_stale": True}]}, mandatory_action_ids=[], forbidden_action_ids=[], blocked_action_ids=[], mandatory_confirmation_ids=[])
    assert result["plan_valid"] is False
    assert result["requires_human_confirmation"] is True


def test_conflicts_have_distinct_control_actions():
    assert map_conflict("stale_state")["control_action"] == "refresh_state"
    assert map_conflict("missing_critical_state")["control_action"] == "block_action"
    assert map_conflict("ood_capability_gap")["control_action"] == "fail_closed"
