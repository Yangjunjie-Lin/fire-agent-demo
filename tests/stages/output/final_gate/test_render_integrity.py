from __future__ import annotations

from fire_agent_demo.runtime.stages.output.final_gate.service import apply_final_gate

from tests.stages.output.conftest import make_context
from fire_agent_demo.runtime.stages.output.composer import build_composition_result


def _gate(context: dict, composition: dict, display_text: str) -> dict:
    return apply_final_gate(
        briefing=composition["structured_briefing"],
        display_text=display_text,
        canonical_input=context["canonical_input"],
        routing_plan=context["routing_plan"],
        risk_assessment=context["risk_assessment"],
        safety_result=context["safety_result"],
        hitl_result=context["hitl_result"],
        render_plan=composition["render_plan"],
        escp_result=context["escp_result"],
        evidence_registry=context["evidence_registry"],
        output_language="en",
    )


def test_display_text_action_injection_is_blocked() -> None:
    context = make_context()
    composition = build_composition_result(**context, output_language="en")
    final = _gate(
        context,
        composition,
        composition["display_text"] + "\n- [ACT_INJECTED] Execute now",
    )
    assert final["release_status"] == "blocked_by_integrity"
    assert "ACT_INJECTED" not in final["display_text"]
    assert final["visible_actions"] == []


def test_deleting_safety_notice_is_blocked() -> None:
    context = make_context()
    composition = build_composition_result(**context, output_language="en")
    attacked = composition["display_text"].replace(
        "No real-world action is authorized. Real-world automatic execution is prohibited.",
        "",
    )
    final = _gate(context, composition, attacked)
    assert final["release_status"] == "blocked_by_integrity"


def test_render_plan_tampering_is_blocked() -> None:
    context = make_context()
    composition = build_composition_result(**context, output_language="en")
    composition["render_plan"]["template_bundle_sha256"] = "0" * 64
    final = _gate(context, composition, composition["display_text"])
    assert final["release_status"] == "blocked_by_integrity"


def test_render_plan_order_tampering_is_blocked() -> None:
    context = make_context()
    composition = build_composition_result(**context, output_language="en")
    composition["render_plan"]["ordered_content_unit_ids"].reverse()
    final = _gate(context, composition, composition["display_text"])
    integrity = final["render_integrity_validation"]
    assert final["release_status"] == "blocked_by_integrity"
    assert integrity["input_composer_integrity"]["valid"] is False
    assert "render_plan_order_mismatch" in integrity["reason_codes"]


def test_final_gate_rebuilds_and_validates_the_filtered_plan() -> None:
    context = make_context()
    composition = build_composition_result(**context, output_language="en")
    assert all(
        item["claim_type"] != "release_status_notice"
        for item in composition["structured_briefing"]["content_units"]
    )
    final = _gate(context, composition, composition["display_text"])
    integrity = final["render_integrity_validation"]
    assert integrity["input_composer_integrity"]["valid"] is True
    assert integrity["release_plan_integrity"]["valid"] is True
    assert integrity["final_render_integrity"]["valid"] is True
    assert any(
        item["claim_type"] == "release_status_notice"
        for item in final["render_plan"]["render_items"]
    )


def test_unknown_nested_briefing_field_fails_runtime_schema_gate() -> None:
    context = make_context()
    composition = build_composition_result(**context, output_language="en")
    composition["structured_briefing"]["composition_audit"][
        "unknown_security_field"
    ] = True
    final = _gate(context, composition, composition["display_text"])
    assert final["release_status"] == "blocked_by_integrity"
    assert final["visible_actions"] == []
    assert final["schema_validation"]["valid"] is False
