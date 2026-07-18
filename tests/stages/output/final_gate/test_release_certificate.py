from __future__ import annotations

from copy import deepcopy

import pytest

from fire_agent_demo.runtime.stages.output.final_gate.release_policy import load_composer_policy
from fire_agent_demo.runtime.stages.output.final_gate.release_certificate import (
    verify_release_certificate,
    verify_release_certificate_with_context,
)

from tests.stages.output.conftest import make_context, run_release_assurance_case


def _verify(result: dict, context: dict) -> bool:
    composition = result["composition"]
    final = result["final"]
    return verify_release_certificate_with_context(
        final,
        policy=load_composer_policy(),
        safety_result=context["safety_result"],
        hitl_result=context["hitl_result"],
        risk_assessment=context["risk_assessment"],
        evidence_registry=context["evidence_registry"],
        structured_briefing=final.get("internal_briefing")
        or composition["structured_briefing"],
        render_plan=final.get("render_plan") or composition["render_plan"],
        rendered_text=final["display_text"],
        user_visible_response=final["user_visible_response"],
    )


def test_release_certificate_verifies_with_full_context() -> None:
    context = make_context()
    result = run_release_assurance_case(context)
    assert verify_release_certificate(result["final"])
    assert _verify(result, context)


@pytest.mark.parametrize(
    "target",
    [
        "policy",
        "safety",
        "hitl",
        "risk",
        "evidence",
        "briefing",
        "plan",
        "text",
        "response",
        "certificate_id",
    ],
)
def test_any_bound_context_tamper_is_detected(target: str) -> None:
    context = make_context()
    result = run_release_assurance_case(context)
    attacked_context = deepcopy(context)
    attacked_result = deepcopy(result)
    if target == "policy":
        policy = load_composer_policy()
        policy["max_output_length"] += 1
        assert not verify_release_certificate_with_context(
            attacked_result["final"],
            policy=policy,
            safety_result=attacked_context["safety_result"],
            hitl_result=attacked_context["hitl_result"],
            risk_assessment=attacked_context["risk_assessment"],
            evidence_registry=attacked_context["evidence_registry"],
            structured_briefing=attacked_result["final"].get("internal_briefing")
            or attacked_result["composition"]["structured_briefing"],
            render_plan=attacked_result["final"].get("render_plan")
            or attacked_result["composition"]["render_plan"],
            rendered_text=attacked_result["final"]["display_text"],
            user_visible_response=attacked_result["final"]["user_visible_response"],
        )
        return
    if target == "safety":
        attacked_context["safety_result"]["decision_status"] = "blocked"
    elif target == "hitl":
        attacked_context["hitl_result"]["status"] = "rejected_or_needs_revision"
    elif target == "risk":
        attacked_context["risk_assessment"]["confidence_score"] = 0.1
    elif target == "evidence":
        attacked_context["evidence_registry"]["rule_ids"].append("RULE_FAKE")
    elif target == "briefing":
        attacked_result["final"]["internal_briefing"]["scenario"]["incident_type"] = "tampered"
    elif target == "plan":
        attacked_result["final"]["render_plan"]["language"] = "zh-CN"
    elif target == "text":
        attacked_result["final"]["display_text"] += "tampered"
    elif target == "response":
        attacked_result["final"]["user_visible_response"]["display_text"] += "tampered"
    elif target == "certificate_id":
        attacked_result["final"]["release_certificate"]["certificate_id"] = "RELCERT_" + "0" * 24
    assert not _verify(attacked_result, attacked_context)
