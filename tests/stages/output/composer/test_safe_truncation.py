from __future__ import annotations

from copy import deepcopy

from fire_agent_demo.runtime.stages.safety.checker.serialization import canonical_sha256
from fire_agent_demo.runtime.stages.output.composer import build_composition_result
from fire_agent_demo.runtime.stages.output.final_gate.service import apply_final_gate
from fire_agent_demo.runtime.stages.output.final_gate.release_policy import load_composer_policy
from fire_agent_demo.runtime.stages.output.contracts.authority_projection import build_hitl_release_receipt

from tests.stages.output.conftest import _certificate, make_context


def test_action_limit_truncates_complete_units_and_preserves_notice() -> None:
    context = make_context()
    actions = [
        {"action_id": f"ACT_SAFE_{index:02d}"} for index in range(5)
    ]
    context["safety_result"]["safety_approved_actions"] = deepcopy(actions)
    context["safety_result"]["approved_candidate_actions"] = deepcopy(actions)
    context["safety_result"]["action_decisions"] = [
        {
            "action_id": action["action_id"],
            "decision": "approved",
            "severity": "medium",
            "policy_ids": ["POLICY_PROOF_SUPPORT_M2"],
            "obligation_ids": [f"OBL_{action['action_id']}"],
            "supporting_rule_ids": ["RULE_RESCUE"],
            "supporting_evidence_ids": [],
            "supporting_state_ids": [],
            "support_status": "supported",
        }
        for action in actions
    ]
    context["escp_result"]["selected_actions"] = deepcopy(actions)
    unsigned = dict(context["safety_result"])
    unsigned.pop("assurance_certificate")
    context["safety_result"]["assurance_certificate"] = _certificate(unsigned)
    context["hitl_result"]["hitl_release_receipt"] = build_hitl_release_receipt(
        context["safety_result"], context["hitl_result"]
    )
    policy = load_composer_policy()
    policy["max_visible_actions"] = 2
    payload = dict(policy)
    payload.pop("policy_bundle_sha256")
    policy["policy_bundle_sha256"] = canonical_sha256(payload)
    composition = build_composition_result(
        **context, output_language="en", composer_policy=policy
    )
    assert len(
        [
            item
            for item in composition["render_plan"]["render_items"]
            if item["claim_type"] == "approved_action"
        ]
    ) == 2
    assert composition["render_plan"]["truncation_plan"][
        "omitted_content_unit_ids"
    ]
    final = apply_final_gate(
        briefing=composition["structured_briefing"],
        display_text=composition["display_text"],
        canonical_input=context["canonical_input"],
        routing_plan=context["routing_plan"],
        risk_assessment=context["risk_assessment"],
        safety_result=context["safety_result"],
        hitl_result=context["hitl_result"],
        render_plan=composition["render_plan"],
        escp_result=context["escp_result"],
        evidence_registry=context["evidence_registry"],
        output_language="en",
        composer_policy=policy,
    )
    assert len(final["visible_actions"]) == 2
    assert final["user_visible_response"]["safety_notice_present"] is True
    assert "Real-world automatic execution is prohibited" in final["display_text"]
