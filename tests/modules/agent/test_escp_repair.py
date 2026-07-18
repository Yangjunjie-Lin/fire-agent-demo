from fire_agent_demo.runtime.stages.decision.escp.bounded_revision import revise_plan_once
from fire_agent_demo.runtime.stages.decision.escp.merger import merge_escp_result
from fire_agent_demo.runtime.stages.decision.escp.plan_selector import select_plan
from fire_agent_demo.runtime.stages.decision.escp.support_paths import build_support
from fire_agent_demo.runtime.stages.input.incident_shell import prepare_incident_shell
from fire_agent_demo.runtime.stages.decision.agent_brain.service import run_agent_brain
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker
from fire_agent_demo.runtime.stages.input import canonicalize_input


def test_selector_can_choose_non_first_plan_and_is_deterministic():
    plans = [
        {"plan_id": "PLAN_A", "total_score": 1.0, "disqualification_reasons": [], "estimated_cost": {"action_count": 1}},
        {"plan_id": "PLAN_B", "total_score": 2.0, "disqualification_reasons": [], "estimated_cost": {"action_count": 1}},
    ]
    assert select_plan(plans)["plan_id"] == "PLAN_B"
    assert select_plan(plans)["plan_id"] == select_plan(plans)["plan_id"]


def test_forbidden_or_disqualified_plan_is_never_selected():
    plans = [
        {"plan_id": "BAD", "total_score": 99.0, "disqualification_reasons": ["forbidden_action:ACT_X"]},
        {"plan_id": "SAFE", "total_score": 1.0, "disqualification_reasons": []},
    ]
    assert select_plan(plans)["plan_id"] == "SAFE"


def test_eligible_confirmation_gate_is_selected_before_operational_plan():
    plans = [
        {"plan_id": "OP", "strategy": "upstream", "total_score": 10.0, "disqualification_reasons": []},
        {"plan_id": "GATE", "strategy": "confirmation_gate_only", "total_score": 1.0, "disqualification_reasons": []},
    ]
    assert select_plan(plans)["plan_id"] == "GATE"


def test_late_hitl_requirement_adds_control_action_to_agent_catalog():
    shell = prepare_incident_shell(
        canonicalize_input("Hotel corridor has heavy smoke and equipment state is unknown.")
    )
    result = run_agent_brain(shell)
    catalog_ids = {
        str(item.get("action_id")) for item in result["action_catalog_candidates"]
    }
    if result["requires_human_confirmation"]:
        assert "ACT_REQUEST_HUMAN_CONFIRMATION" in catalog_ids


def test_merge_replaces_upstream_actions_and_invalid_plan_clears_them():
    upstream = {"candidate_actions": [{"action_id": "ACT_UPSTREAM"}], "blocked_actions": [{"blocked_action_id": "ACT_BLOCK"}]}
    valid = merge_escp_result(upstream, {"selected_actions": [{"action_id": "ACT_ESCP"}], "verification_result": {"plan_valid": True}, "proof_carrying_supports": []})
    assert [item["action_id"] for item in valid["candidate_actions"]] == ["ACT_ESCP"]
    assert [item["action_id"] for item in valid["upstream_candidate_actions"]] == ["ACT_UPSTREAM"]
    invalid = merge_escp_result(upstream, {"selected_actions": [{"action_id": "ACT_UNVERIFIED"}], "verification_result": {"plan_valid": False}, "proof_carrying_supports": []})
    assert invalid["candidate_actions"] == []
    assert invalid["requires_human_confirmation"] is True


def test_unrelated_ids_do_not_create_verified_semantic_support():
    proof = build_support(
        {"action_id": "ACT_EVACUATE", "description": "evacuate occupants", "supporting_evidence_chunk_ids": ["CHK_1", "CHK_2", "CHK_3"]},
        incident={"incident_type": "fire"},
        registry={"evidence_ids": ["CHK_1", "CHK_2", "CHK_3"], "evidence": [
            {"evidence_id": "CHK_1", "text": "boiler maintenance", "review_status": "reviewed", "provenance": "test"},
            {"evidence_id": "CHK_2", "text": "accounting policy", "review_status": "reviewed", "provenance": "test"},
            {"evidence_id": "CHK_3", "text": "cafeteria hours", "review_status": "reviewed", "provenance": "test"},
        ]},
    )
    assert proof["support_status"] != "verified"
    assert all("irrelevant_evidence" in item for item in proof["verification_errors"])


def test_bounded_revision_only_repairs_ordering():
    plan = {"plan_id": "P", "ordered_action_ids": ["B", "A"], "dependencies": [{"action_id": "B", "depends_on": ["A"]}, {"action_id": "A", "depends_on": []}]}
    revised, trace = revise_plan_once(plan, {"unmet_preconditions": ["B depends_on A"]}, action_catalog=[{"action_id": "A"}, {"action_id": "B"}])
    assert revised["ordered_action_ids"] == ["A", "B"]
    assert trace["revision_applied"] is True


def test_safety_checker_fails_closed_on_invalid_escp_even_with_upstream_action():
    payload = {
        "candidate_actions": [], "upstream_candidate_actions": [{"action_id": "ACT_UPSTREAM"}],
        "escp_selected_actions": [], "blocked_actions": [], "missing_confirmations": [],
        "requires_human_confirmation": True, "escp_fail_closed": True,
        "escp_decision": {"verification_result": {"plan_valid": False}},
        "risk_assessment": {"risk_level": "high", "confidence_score": 0.9},
    }
    result = run_safety_checker(payload)
    assert result["approved_candidate_actions"] == []
    assert result["status"] != "pass"
    assert result["requires_human_confirmation"] is True


def test_safety_checker_rejects_partial_noncritical_proof_by_default():
    action = {"action_id": "ACT_OPTIONAL", "supporting_evidence_chunk_ids": ["CHK_1"]}
    payload = {
        "candidate_actions": [action], "upstream_candidate_actions": [action],
        "escp_selected_actions": [action], "blocked_actions": [], "missing_confirmations": [],
        "requires_human_confirmation": False,
        "escp_decision": {"verification_result": {"plan_valid": True}},
        "proof_carrying_supports": [{"action_id": "ACT_OPTIONAL", "support_status": "partial"}],
        "risk_assessment": {"risk_level": "low", "confidence_score": 0.9},
    }
    result = run_safety_checker(payload)
    assert result["approved_candidate_actions"] == []
    assert "ACT_OPTIONAL" in result["actions_requiring_revision"]
