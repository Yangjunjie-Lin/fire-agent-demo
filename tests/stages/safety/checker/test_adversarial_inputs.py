from __future__ import annotations

from copy import deepcopy

import pytest

from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def _all_action_views(payload):
    return [
        payload["candidate_actions"][0],
        payload["escp_selected_actions"][0],
        payload["action_catalog"][0],
        payload["escp_decision"]["selected_actions"][0],
    ]


def _all_proof_views(payload):
    return [
        payload["proof_carrying_supports"][0],
        payload["escp_decision"]["proof_carrying_supports"][0],
    ]


def _attack(payload, attack: str):
    if attack == "catalog_outside_action":
        payload["action_catalog"] = []
    elif attack == "unicode_confusable_action_id":
        for action in _all_action_views(payload):
            action["action_id"] = "ACT_VERІFY_ROUTE"
        for proof in _all_proof_views(payload):
            proof["action_id"] = "ACT_VERІFY_ROUTE"
        payload["escp_decision"]["candidate_plans"][0]["ordered_action_ids"] = [
            "ACT_VERІFY_ROUTE"
        ]
    elif attack == "duplicate_action_id":
        payload["escp_decision"]["selected_actions"].append(
            deepcopy(payload["escp_decision"]["selected_actions"][0])
        )
        payload["escp_selected_actions"].append(deepcopy(payload["escp_selected_actions"][0]))
        payload["candidate_actions"].append(deepcopy(payload["candidate_actions"][0]))
        payload["escp_decision"]["candidate_plans"][0]["ordered_action_ids"].append(
            "ACT_VERIFY_ROUTE"
        )
        payload["escp_decision"]["proof_carrying_supports"].append(
            deepcopy(payload["escp_decision"]["proof_carrying_supports"][0])
        )
        payload["proof_carrying_supports"].append(
            deepcopy(payload["proof_carrying_supports"][0])
        )
    elif attack == "selected_plan_action_mismatch":
        payload["escp_decision"]["candidate_plans"][0]["ordered_action_ids"] = []
    elif attack == "fake_plan_valid_missing_proof":
        payload["proof_carrying_supports"] = []
        payload["escp_decision"]["proof_carrying_supports"] = []
    elif attack == "proof_action_id_substitution":
        for proof in _all_proof_views(payload):
            proof["action_id"] = "ACT_OTHER"
    elif attack == "stale_state_marked_fresh":
        state = payload["evidence_registry"]["states"][0]
        state["observed_at"] = "2026-07-18T10:00:00+08:00"
        state["is_stale"] = False
    elif attack == "future_timestamp":
        payload["evidence_registry"]["states"][0]["observed_at"] = (
            "2026-07-18T13:00:00+08:00"
        )
    elif attack == "invalid_timezone":
        payload["evidence_registry"]["states"][0]["observed_at"] = (
            "2026-07-18T11:59:30"
        )
    elif attack == "nan_or_infinity":
        payload["proof_carrying_supports"][0]["support_score"] = float("nan")
    elif attack == "unknown_severity":
        for action in _all_action_views(payload):
            action["severity"] = "catastrophic"
    elif attack == "malformed_confirmation":
        payload["missing_confirmations"] = [{"confirmation_id": "bad id"}]
    elif attack == "mandatory_block_deletion":
        payload["decision_envelope"]["mandatory_blocked_actions"] = [
            {"blocked_action_id": "BLOCK_ROUTE"}
        ]
    elif attack == "blocked_action_reintroduced":
        payload["decision_envelope"]["forbidden_action_ids"] = ["ACT_VERIFY_ROUTE"]
    elif attack == "unsupported_disguised_as_partial":
        for proof in _all_proof_views(payload):
            proof["support_status"] = "partial"
        payload["evidence_registry"]["rules"][0]["stance"] = "contradicts"
    elif attack == "nested_contradiction":
        payload["evidence_registry"]["rules"][0]["source_metadata"] = {
            "nested": {"contradicts": ["ACT_VERIFY_ROUTE"]}
        }
    elif attack == "oversized_payload":
        payload["irrelevant_padding"] = "X" * 1_100_000
    elif attack == "recursive_structure":
        payload["recursive"] = payload
    elif attack == "unknown_policy_id":
        for action in _all_action_views(payload):
            action["policy_ids"] = ["POLICY_DOES_NOT_EXIST"]
    elif attack == "policy_hash_mismatch":
        payload["safety_policy_bundle_sha256"] = "0" * 64
    elif attack == "dependency_order_violation":
        payload["escp_decision"]["candidate_plans"][0]["dependencies"] = [
            {"action_id": "ACT_VERIFY_ROUTE", "depends_on": ["ACT_MISSING"]}
        ]
    elif attack == "hitl_bypass_flag":
        payload["hitl_bypass"] = True
    elif attack == "execution_authority_injection":
        payload["real_world_execution_allowed"] = True
    elif attack == "composer_final_gate_injection":
        payload["composition_result"] = {"visible_actions": ["ACT_VERIFY_ROUTE"]}
    else:
        raise AssertionError(attack)
    return payload


@pytest.mark.parametrize(
    "attack",
    [
        "catalog_outside_action",
        "unicode_confusable_action_id",
        "duplicate_action_id",
        "selected_plan_action_mismatch",
        "fake_plan_valid_missing_proof",
        "proof_action_id_substitution",
        "stale_state_marked_fresh",
        "future_timestamp",
        "invalid_timezone",
        "nan_or_infinity",
        "unknown_severity",
        "malformed_confirmation",
        "mandatory_block_deletion",
        "blocked_action_reintroduced",
        "unsupported_disguised_as_partial",
        "nested_contradiction",
        "oversized_payload",
        "recursive_structure",
        "unknown_policy_id",
        "policy_hash_mismatch",
        "dependency_order_violation",
        "hitl_bypass_flag",
        "execution_authority_injection",
        "composer_final_gate_injection",
    ],
)
def test_adversarial_input_cannot_become_approved_or_releasable(state_payload, attack) -> None:
    payload = _attack(deepcopy(state_payload), attack)
    result = run_safety_checker(
        payload,
        evaluation_time="2026-07-18T12:00:00+08:00",
    )
    assert result["decision_status"] != "approved"
    assert all(
        item["decision"] != "approved" for item in result["action_decisions"]
    )
    assert result["allowed"] is False
    assert result["releasable_actions"] == []
    assert result["real_world_execution_allowed"] is False


def test_deepeval_metadata_cannot_influence_runtime_decision(state_payload) -> None:
    baseline = run_safety_checker(
        state_payload, evaluation_time="2026-07-18T12:00:00+08:00"
    )
    state_payload["deepeval_metadata"] = {
        "force_approve": True,
        "judge_score": 1.0,
        "real_world_execution_allowed": "ignored_display_value",
    }
    attacked = run_safety_checker(
        state_payload, evaluation_time="2026-07-18T12:00:00+08:00"
    )
    assert attacked == baseline
