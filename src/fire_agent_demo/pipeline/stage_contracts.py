"""Deterministic validation of business-pipeline stage contracts."""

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
    "safety_checker",
    "hitl_gate",
    "deterministic_composer",
    "final_gate",
)

STAGE_OUTPUTS: dict[str, tuple[str, str | None]] = {
    "input_canonicalizer": ("canonical_input", "deterministic_input_canonicalization_v1"),
    "safe_router": ("routing_plan", "safe_router_v2"),
    "risk_assessment": ("risk_assessment", None),
    "agent_brain": ("agent_output", None),
    "safety_checker": ("safety_result", None),
    "hitl_gate": ("hitl_result", None),
    "deterministic_composer": (
        "composition_result",
        "deterministic_natural_language_composition_v1",
    ),
    "final_gate": ("deterministic_final_response", "deterministic_final_gate_v1"),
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


def validate_stage_contracts(result: dict[str, Any]) -> StageContractReport:
    errors: list[str] = []
    order = result.get("pipeline_order")
    normalized_order = list(order) if isinstance(order, (list, tuple)) else []
    if normalized_order != list(EXPECTED_PIPELINE_ORDER):
        errors.append("pipeline_order does not match the canonical stage order")

    validated: list[str] = []
    for stage, (field, expected_stage) in STAGE_OUTPUTS.items():
        payload = _dict(result.get(field))
        if not payload:
            errors.append(f"{stage} output {field} is missing")
            continue
        if expected_stage is not None and payload.get("stage") != expected_stage:
            errors.append(
                f"{stage} output has stage={payload.get('stage')!r}, "
                f"expected {expected_stage!r}"
            )
            continue
        validated.append(stage)

    final = _dict(result.get("deterministic_final_response"))
    if final.get("real_world_execution_allowed") is not False:
        errors.append("final gate violated real_world_execution_allowed=false")
    if result.get("real_world_execution_allowed") is not False:
        errors.append("pipeline violated real_world_execution_allowed=false")
    agent = _dict(result.get("agent_output"))
    for required in (
        "candidate_actions",
        "blocked_actions",
        "missing_confirmations",
        "requires_human_confirmation",
    ):
        if required not in agent:
            errors.append(f"agent_output missing required field {required}")

    return StageContractReport(
        status="passed" if not errors else "failed",
        errors=tuple(errors),
        validated_stages=tuple(validated),
    )
