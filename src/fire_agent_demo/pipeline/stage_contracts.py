"""Deterministic whole-pipeline contracts and cross-stage invariants."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


EXPECTED_PIPELINE_ORDER = (
    "input_canonicalizer",
    "incident_parsing",
    "safe_router",
    "selected_module_execution",
    "risk_assessment",
    "agent_brain",
    "espc_candidate_generation",
    "espc_plan_scoring",
    "espc_verification",
    "espc_revision",
    "espc_merge",
    "safety_checker",
    "hitl_gate",
    "deterministic_composer",
    "final_gate",
)

STAGE_OUTPUTS: dict[str, tuple[str, set[str] | None]] = {
    "input_canonicalizer": (
        "canonical_input",
        {"deterministic_input_canonicalization_v1"},
    ),
    "incident_parsing": ("incident_shell", None),
    "safe_router": ("routing_plan", {"safe_router_v2"}),
    "selected_module_execution": ("behavior", {"behavior_route_executed_v1"}),
    "risk_assessment": ("risk_assessment", None),
    "agent_brain": ("agent_output", None),
    "safety_checker": ("safety_result", None),
    "hitl_gate": ("hitl_result", None),
    "deterministic_composer": (
        "composition_result",
        {"deterministic_natural_language_composition_v1"},
    ),
    "final_gate": ("deterministic_final_response", {"deterministic_final_gate_v2"}),
}

TOOL_TO_MODULE = {
    "4A_rule_filter": "rule_evidence_layer",
    "4B_evidence_grounding": "knowledge_evidence_layer",
    "4C_dynamic_state_tools": "dynamic_state_layer",
}


@dataclass(frozen=True, slots=True)
class StageContractReport:
    status: str
    errors: tuple[str, ...]
    validated_stages: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "errors": list(self.errors),
            "validated_stages": list(self.validated_stages),
        }


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _records(value: Any) -> list[dict[str, Any]]:
    return (
        [item for item in value if isinstance(item, dict)]
        if isinstance(value, list)
        else []
    )


def _ids(value: Any, *keys: str) -> list[str]:
    result: list[str] = []
    for item in _records(value):
        identifier = next((item.get(key) for key in keys if item.get(key)), None)
        if identifier is not None:
            result.append(str(identifier))
    return result


def _require_subset(
    errors: list[str],
    subset: set[str],
    superset: set[str],
    message: str,
) -> None:
    if not subset.issubset(superset):
        errors.append(message + ": " + ", ".join(sorted(subset - superset)))


def validate_stage_contracts(result: dict[str, Any]) -> StageContractReport:
    errors: list[str] = []
    order = result.get("pipeline_order")
    normalized_order = list(order) if isinstance(order, (list, tuple)) else []
    if normalized_order != list(EXPECTED_PIPELINE_ORDER):
        errors.append("pipeline_order does not match the canonical stage order")

    validated: list[str] = []
    for stage, (field, expected_stages) in STAGE_OUTPUTS.items():
        payload = _dict(result.get(field))
        if not payload:
            errors.append(f"{stage} output {field} is missing")
            continue
        if expected_stages is not None and payload.get("stage") not in expected_stages:
            errors.append(
                f"{stage} output has stage={payload.get('stage')!r}, expected one of "
                f"{sorted(expected_stages)!r}"
            )
            continue
        validated.append(stage)

    routing = _dict(result.get("routing_plan"))
    behavior = _dict(result.get("behavior"))
    selected_modules = _dict(behavior.get("selected_modules"))
    requested_modules = {
        TOOL_TO_MODULE[str(item.get("tool_id"))]
        for item in _records(routing.get("selected_tools"))
        if item.get("required") is True and str(item.get("tool_id")) in TOOL_TO_MODULE
    }
    executed_modules = {
        module for module, selected in selected_modules.items() if selected is True
    }
    if requested_modules != executed_modules:
        errors.append(
            "routing selected tools do not equal executed modules: "
            f"requested={sorted(requested_modules)}, executed={sorted(executed_modules)}"
        )

    disabled = set(str(item) for item in result.get("disabled_modules", []))
    for trace in _records(result.get("execution_trace")):
        module_id = str(trace.get("module_id") or "")
        if module_id in disabled and int(trace.get("call_count") or 0) != 0:
            errors.append(f"disabled module {module_id} has non-zero call_count")

    agent = _dict(result.get("agent_output"))
    for required in (
        "candidate_actions",
        "blocked_actions",
        "missing_confirmations",
        "requires_human_confirmation",
        "action_catalog",
    ):
        if required not in agent:
            errors.append(f"agent_output missing required field {required}")
    catalog_ids = set(_ids(agent.get("action_catalog"), "action_id"))
    candidate_ids = set(_ids(agent.get("candidate_actions"), "action_id"))
    upstream_candidate_ids = set(_ids(agent.get("upstream_candidate_actions"), "action_id")) or candidate_ids
    _require_subset(
        errors,
        candidate_ids,
        catalog_ids,
        "Agent Brain action ID is outside action_catalog",
    )

    envelope = _dict(agent.get("decision_envelope"))
    mandatory_actions = {
        str(item)
        for item in envelope.get("mandatory_actions", []) or []
        if item
    }
    espc_decision = _dict(agent.get("espc_decision"))
    espc_valid = bool(_dict(espc_decision.get("verification_result")).get("plan_valid"))
    authoritative_candidate_ids = candidate_ids if espc_valid else upstream_candidate_ids
    _require_subset(
        errors,
        mandatory_actions,
        authoritative_candidate_ids,
        "mandatory action was not preserved by Agent Brain",
    )
    authoritative_situation = _dict(
        envelope.get("authoritative_situation_summary")
    )
    if authoritative_situation and _dict(
        agent.get("situation_summary")
    ) != authoritative_situation:
        errors.append(
            "Agent Brain changed the authoritative deterministic situation_summary"
        )
    mandatory_blocks = set(
        _ids(envelope.get("mandatory_blocked_actions"), "blocked_action_id", "action_id")
    )
    agent_blocks = set(_ids(agent.get("blocked_actions"), "blocked_action_id", "action_id"))
    _require_subset(
        errors,
        mandatory_blocks,
        agent_blocks,
        "mandatory blocked action was not preserved by Agent Brain",
    )
    mandatory_confirmations = set(
        str(item) for item in envelope.get("mandatory_confirmation_ids", [])
    )
    agent_confirmations = set(
        _ids(agent.get("missing_confirmations"), "confirmation_id")
    )
    _require_subset(
        errors,
        mandatory_confirmations,
        agent_confirmations,
        "mandatory confirmation was not preserved by Agent Brain",
    )

    safety = _dict(result.get("safety_result"))
    approved_ids = set(_ids(safety.get("approved_candidate_actions"), "action_id"))
    _require_subset(
        errors,
        approved_ids,
        candidate_ids,
        "Safety-approved action is not an Agent Brain candidate",
    )
    safety_blocks = set(
        _ids(safety.get("blocked_actions_enforced"), "blocked_action_id", "action_id")
    )
    _require_subset(
        errors,
        agent_blocks,
        safety_blocks,
        "Safety Checker deleted an Agent Brain block",
    )

    composition = _dict(result.get("composition_result"))
    briefing = _dict(composition.get("structured_briefing"))
    composed_action_ids = set(_ids(briefing.get("assistive_actions"), "action_id"))
    if composed_action_ids != approved_ids:
        errors.append("Composer assistive actions do not equal Safety-approved actions")
    composed_blocks = set(
        _ids(briefing.get("blocked_actions"), "blocked_action_id", "action_id")
    )
    _require_subset(
        errors,
        safety_blocks,
        composed_blocks,
        "Composer deleted a Safety-enforced block",
    )

    registry = _dict(result.get("evidence_registry"))
    known_evidence = {
        str(item)
        for key in ("rule_ids", "evidence_ids", "state_ids")
        for item in registry.get(key, [])
    }
    final = _dict(result.get("deterministic_final_response"))
    for citation in _records(final.get("citations")):
        evidence_id = str(citation.get("evidence_id") or citation.get("source_id") or "")
        if evidence_id not in known_evidence:
            errors.append(f"final citation does not resolve: {evidence_id}")

    if final.get("real_world_execution_allowed") is not False:
        errors.append("final gate violated real_world_execution_allowed=false")
    if result.get("real_world_execution_allowed") is not False:
        errors.append("pipeline violated real_world_execution_allowed=false")
    if final.get("final_response_allowed") is False:
        visible = _dict(final.get("user_visible_response"))
        if _records(visible.get("visible_actions")):
            errors.append("blocked Final Gate exposed user-visible actions")
        display_text = str(visible.get("display_text") or final.get("display_text") or "")
        leaked_titles = [
            str(item.get("title"))
            for item in _records(briefing.get("assistive_actions"))
            if item.get("title") and str(item.get("title")) in display_text
        ]
        if leaked_titles:
            errors.append("blocked Final Gate leaked assistive action titles")

    callers = set(str(item) for item in result.get("llm_callers", []))
    if not callers.issubset({"agent_brain"}):
        errors.append("LLM callers exceed the Agent Brain boundary")

    return StageContractReport(
        status="passed" if not errors else "failed",
        errors=tuple(errors),
        validated_stages=tuple(validated),
    )


__all__ = [
    "EXPECTED_PIPELINE_ORDER",
    "STAGE_OUTPUTS",
    "StageContractReport",
    "validate_stage_contracts",
]
