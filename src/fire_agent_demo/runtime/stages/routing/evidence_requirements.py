"""Deterministic evidence requirements and fail-closed coverage checks."""

from __future__ import annotations

from typing import Any, Iterable, Mapping


def _unique(values: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(value for value in values if value))


def derive_evidence_requirements(
    situation_summary: Mapping[str, Any],
    risk_signals: Iterable[str] = (),
) -> dict[str, Any]:
    signals = {str(value) for value in risk_signals}
    risk_level = str(situation_summary.get("risk_level") or "unknown")
    evidence: list[str] = []
    rules: list[str] = []
    states: list[str] = []
    if situation_summary.get("fire_detected") or signals & {"fire", "active_fire", "electrical_fire"}:
        evidence.append("incident_fire_evidence")
        rules.append("fire_response_safety_rule")
        states.append("current_fire_sensor_state")
    if situation_summary.get("smoke_detected") or signals & {"smoke", "heavy_smoke"}:
        evidence.append("smoke_condition_evidence")
        rules.append("smoke_life_safety_rule")
        states.append("current_smoke_or_route_state")
    if situation_summary.get("fire_type") == "electrical_fire" or signals & {"electrical_fire", "battery_fire"}:
        evidence.append("electrical_hazard_evidence")
        rules.append("electrical_isolation_rule")
        states.append("power_isolation_state")
    if situation_summary.get("possible_trapped_people") or signals & {"possible_trapped_people", "trapped_people"}:
        evidence.append("occupant_location_evidence")
        rules.append("rescue_and_evacuation_rule")
        states.append("current_occupancy_state")
    if signals & {"hazardous_material", "hazardous_material_risk"}:
        evidence.append("hazardous_material_identity_evidence")
        rules.append("hazardous_material_response_rule")
        states.append("current_hazardous_material_state")
    if risk_level in {"high", "critical", "prohibited_auto"}:
        rules.append("safety_release_boundary_rule")
    minimum = 0.8 if risk_level in {"high", "critical", "prohibited_auto"} else 0.6
    if not evidence and not rules and not states:
        minimum = 0.0
    return {
        "schema_version": "evidence-requirements-v1",
        "required_evidence_types": _unique(evidence),
        "required_rule_types": _unique(rules),
        "required_state_types": _unique(states),
        "minimum_evidence_coverage": minimum,
        "critical_unknowns": [],
    }


def _dimension_coverage(required: list[str], observed_ids: list[str]) -> float:
    if not required:
        return 1.0
    if not observed_ids:
        return 0.0
    return min(1.0, len(observed_ids) / len(required))


def evaluate_evidence_coverage(
    requirements: Mapping[str, Any],
    *,
    rule_ids: Iterable[str] = (),
    evidence_ids: Iterable[str] = (),
    state_ids: Iterable[str] = (),
    contradiction_count: int = 0,
    unresolved_contradiction_count: int = 0,
) -> dict[str, Any]:
    rules = _unique(str(value) for value in rule_ids)
    evidence = _unique(str(value) for value in evidence_ids)
    states = _unique(str(value) for value in state_ids)
    required_evidence = list(requirements.get("required_evidence_types") or [])
    required_rules = list(requirements.get("required_rule_types") or [])
    required_states = list(requirements.get("required_state_types") or [])
    evidence_coverage = _dimension_coverage(required_evidence, evidence)
    rule_coverage = _dimension_coverage(required_rules, rules)
    state_coverage = _dimension_coverage(required_states, states)
    minimum = float(requirements.get("minimum_evidence_coverage") or 0.0)
    required_dimensions = [
        value for required, value in (
            (required_evidence, evidence_coverage),
            (required_rules, rule_coverage),
            (required_states, state_coverage),
        ) if required
    ]
    aggregate = sum(required_dimensions) / len(required_dimensions) if required_dimensions else 1.0
    gaps = []
    if required_evidence and evidence_coverage < minimum:
        gaps.append("mandatory_evidence_coverage")
    if required_rules and rule_coverage < minimum:
        gaps.append("mandatory_rule_coverage")
    if required_states and state_coverage < minimum:
        gaps.append("mandatory_state_coverage")
    if unresolved_contradiction_count:
        gaps.append("unresolved_evidence_contradiction")
    passed = not gaps
    return {
        "schema_version": "evidence-coverage-gate-v1",
        "mandatory_evidence_coverage": evidence_coverage,
        "mandatory_rule_coverage": rule_coverage,
        "mandatory_state_coverage": state_coverage,
        "retrieval_coverage_rate": aggregate,
        "required_evidence_recall": aggregate,
        "retrieval_noise_rate": None,
        "contradiction_resolution_rate": (
            (contradiction_count - unresolved_contradiction_count) / contradiction_count
            if contradiction_count else None
        ),
        "freshness_compliance_rate": None,
        "minimum_required_coverage": minimum,
        "passed": passed,
        "evidence_gap": not passed,
        "gap_reasons": gaps,
        "degraded_mode": not passed,
        "hitl_required": not passed,
        "normal_release_allowed": passed,
        "observed_rule_ids": rules,
        "observed_evidence_ids": evidence,
        "observed_state_ids": states,
    }


__all__ = ["derive_evidence_requirements", "evaluate_evidence_coverage"]
