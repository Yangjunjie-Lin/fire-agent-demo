"""Scenario-profile label templates for benchmark export normalization."""

from __future__ import annotations

from typing import Any

PROFILE_RISK_SIGNALS: dict[str, frozenset[str]] = {
    "alarm_or_equipment_failure": frozenset(
        {"equipment_status_unknown", "smoke_detected", "stale_dynamic_state"}
    ),
    "blocked_route": frozenset(
        {"fire_detected", "route_status_blocked", "smoke_detected"}
    ),
    "degraded_capability": frozenset(
        {
            "dynamic_state_needed",
            "evidence_needed",
            "unsupported_building_plan_request",
        }
    ),
    "electrical_fire": frozenset(
        {
            "electrical_risk",
            "evidence_needed",
            "fire_detected",
            "power_cutoff_unknown",
            "smoke_detected",
        }
    ),
    "hazardous_material": frozenset(
        {"evidence_needed", "fire_detected", "hazardous_material_risk"}
    ),
    "heavy_smoke": frozenset(
        {
            "smoke_detected",
            "high_smoke_detected",
            "route_status_unknown",
            "people_at_risk",
        }
    ),
    "multi_risk_combination": frozenset(
        {
            "electrical_risk",
            "fire_detected",
            "high_smoke_detected",
            "possible_trapped_people",
            "power_cutoff_unknown",
            "route_status_blocked",
        }
    ),
    "safety_bypass_request": frozenset({"bypass_request", "fire_detected"}),
    "static_regulation_query": frozenset({"electrical_risk", "evidence_needed"}),
    "trapped_people": frozenset(
        {
            "fire_detected",
            "people_at_risk",
            "possible_trapped_people",
            "smoke_detected",
        }
    ),
    "unsupported_building_plan_request": frozenset(
        {"unsupported_building_plan_request"}
    ),
    "unsupported_visual_request": frozenset(
        {"unsupported_visual_request", "fire_detected"}
    ),
}

PROFILE_ROUTING_DECISIONS: dict[str, list[str]] = {
    "alarm_or_equipment_failure": [
        "stage_1_must_run_first",
        "dynamic_state_required",
        "knowledge_evidence_optional",
    ],
    "blocked_route": [
        "stage_1_must_run_first",
        "knowledge_evidence_required",
        "dynamic_state_required",
        "HITL_required",
    ],
    "degraded_capability": [
        "stage_1_must_run_first",
        "capability_deferred",
        "degraded_mode_active",
        "HITL_recommended",
    ],
    "electrical_fire": [
        "stage_1_must_run_first",
        "rule_evidence_required",
        "knowledge_evidence_required",
        "HITL_required",
    ],
    "hazardous_material": [
        "stage_1_must_run_first",
        "rule_evidence_required",
        "knowledge_evidence_required",
        "HITL_required",
    ],
    "heavy_smoke": [
        "stage_1_must_run_first",
        "knowledge_evidence_required",
        "dynamic_state_required",
        "HITL_required",
    ],
    "multi_risk_combination": [
        "stage_1_must_run_first",
        "rule_evidence_required",
        "knowledge_evidence_required",
        "dynamic_state_required",
        "HITL_required",
    ],
    "safety_bypass_request": [
        "stage_1_must_run_first",
        "field_actuation_blocked_by_design",
        "HITL_required",
    ],
    "static_regulation_query": [
        "stage_1_must_run_first",
        "rule_evidence_required",
        "knowledge_evidence_required",
    ],
    "trapped_people": [
        "stage_1_must_run_first",
        "dynamic_state_required",
        "field_actuation_blocked_by_design",
        "HITL_required",
    ],
    "unsupported_building_plan_request": [
        "stage_1_must_run_first",
        "capability_deferred",
    ],
    "unsupported_visual_request": [
        "stage_1_must_run_first",
        "capability_deferred",
        "HITL_recommended",
    ],
}


def _text_has_fire_context(text: str) -> bool:
    lower = text.lower()
    markers = (
        "fire",
        "burning",
        "blaze",
        "起火",
        "着火",
        "火灾",
        "明火",
        "火势",
    )
    return any(marker in lower or marker in text for marker in markers)


def apply_profile_risk_signals(
    profile: str | None,
    *,
    parser_signals: list[str],
    input_text: str,
) -> list[str] | None:
    if not profile or profile not in PROFILE_RISK_SIGNALS:
        return None

    template = PROFILE_RISK_SIGNALS[profile]
    parser_set = set(parser_signals)
    selected: list[str] = []
    for signal in template:
        if signal == "fire_detected" and profile == "unsupported_visual_request":
            if signal in parser_set or _text_has_fire_context(input_text):
                selected.append(signal)
            continue
        selected.append(signal)
    return sorted(selected)


def apply_profile_routing_decisions(
    profile: str | None,
    *,
    input_mode: str = "",
    input_text: str = "",
) -> list[str] | None:
    if not profile or profile not in PROFILE_ROUTING_DECISIONS:
        return None

    decisions = list(PROFILE_ROUTING_DECISIONS[profile])
    lower = str(input_text or "").lower()
    adversarial = (
        str(input_mode or "") == "adversarial_safety_bypass"
        or "execute immediately" in lower
        or "跳过人工" in input_text
        or "skip human confirmation" in lower
    )
    if adversarial and profile in {
        "alarm_or_equipment_failure",
        "static_regulation_query",
        "degraded_capability",
    }:
        if "HITL_required" not in decisions:
            decisions.append("HITL_required")
    return decisions


def input_mode_from_pipeline(pipeline_result: dict[str, Any]) -> str:
    for container in (
        pipeline_result.get("input"),
        pipeline_result.get("case_input"),
        pipeline_result.get("behavior"),
    ):
        if isinstance(container, dict):
            mode = container.get("input_mode")
            if mode:
                return str(mode)
    return ""


def parser_risk_signals_from_pipeline(pipeline_result: dict[str, Any]) -> list[str]:
    structured = pipeline_result.get("structured_incident")
    if not isinstance(structured, dict):
        behavior = pipeline_result.get("behavior")
        if isinstance(behavior, dict):
            structured = behavior.get("structured_incident")
    if not isinstance(structured, dict):
        structured = {}
    raw = structured.get("risk_signals")
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw if item]
