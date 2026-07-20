from __future__ import annotations

from copy import deepcopy

from tests.stages.output.conftest import make_context, run_release_assurance_case


def test_safe_release_is_proof_carrying_and_execution_disabled() -> None:
    result = run_release_assurance_case(make_context())
    final = result["final"]
    assert final["release_status"] == "released"
    assert final["action_briefing_released"] is True
    assert final["visible_actions"][0]["action_id"] == "ACT_RESCUE_PREPARE"
    assert final["citations"]
    assert final["real_world_execution_allowed"] is False
    assert final["release_certificate"]["real_world_execution_allowed"] is False


def test_composer_and_gate_do_not_mutate_upstream_inputs() -> None:
    context = make_context()
    before = deepcopy(context)
    run_release_assurance_case(context)
    assert context == before


def test_revision_action_is_never_published() -> None:
    context = make_context(decision_status="revision_required")
    action = context["safety_result"]["safety_approved_actions"].pop()
    context["safety_result"]["revision_required_actions"] = [action]
    context["safety_result"]["approved_candidate_actions"] = []
    context["safety_result"]["action_decisions"][0]["decision"] = "revision_required"
    unsigned = dict(context["safety_result"])
    unsigned.pop("assurance_certificate")
    from tests.stages.output.conftest import _certificate
    context["safety_result"]["assurance_certificate"] = _certificate(unsigned)
    context["hitl_result"]["hitl_release_receipt"] = __import__(
        "fire_agent_demo.runtime.stages.output.contracts.authority_projection",
        fromlist=["build_hitl_release_receipt"],
    ).build_hitl_release_receipt(context["safety_result"], context["hitl_result"])
    final = run_release_assurance_case(context)["final"]
    assert final["release_status"] == "action_briefing_withheld"
    assert final["visible_actions"] == []


def test_unsupported_language_fails_closed_without_wrong_template() -> None:
    context = make_context()
    composition = __import__(
        "fire_agent_demo.runtime.stages.output.composer", fromlist=["build_composition_result"]
    ).build_composition_result(**context, output_language="fr")
    final = __import__(
        "fire_agent_demo.runtime.stages.output.final_gate.service", fromlist=["apply_final_gate"]
    ).apply_final_gate(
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
        output_language="fr",
    )
    assert final["release_status"] == "unsupported_language_fail_closed"
    assert final["visible_actions"] == []
    assert final["user_visible_response"]["language"] == "und"
