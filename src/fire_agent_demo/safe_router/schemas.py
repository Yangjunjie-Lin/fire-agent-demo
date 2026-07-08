from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from fire_agent_demo.safe_router.constants import (
    SAFE_ROUTER_NAME,
    SAFE_ROUTER_SHORT_NAME,
    SAFE_ROUTER_STAGE,
)


@dataclass
class ToolRoute:
    tool_id: str
    stage: str
    purpose: str
    inputs: list[str]
    outputs: list[str]
    required: bool = True
    status: str = "required"
    reason: str = ""
    depends_on: list[str] = field(default_factory=list)
    policy_ids: list[str] = field(default_factory=list)
    dependency_status: str = "unchecked"
    missing_dependencies: list[str] = field(default_factory=list)
    display_priority: int = 50

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SupervisorPlan:
    stage: str = SAFE_ROUTER_STAGE
    module_name: str = SAFE_ROUTER_NAME
    module_short_name: str = SAFE_ROUTER_SHORT_NAME
    mode: str = "policy_based_safety_aware_fire_emergency_routing"
    orchestration_role: str = "input_normalization_scenario_classification_risk_tagging_evidence_requirement_detection_module_routing"
    innovation_claims: list[dict[str, Any]] = field(default_factory=list)
    ai_stages: list[dict[str, Any]] = field(default_factory=list)
    routing_policy_table: list[dict[str, Any]] = field(default_factory=list)
    normalized_incident: dict[str, Any] = field(default_factory=dict)
    scenario_classification: dict[str, Any] = field(default_factory=dict)
    risk_profile: dict[str, Any] = field(default_factory=dict)
    evidence_requirements: dict[str, Any] = field(default_factory=dict)
    module_routing: dict[str, Any] = field(default_factory=dict)
    incident_features: dict[str, Any] = field(default_factory=dict)
    feature_confidence: dict[str, str] = field(default_factory=dict)
    uncertainty_reasons: list[str] = field(default_factory=list)
    selected_tools: list[ToolRoute] = field(default_factory=list)
    skipped_tools: list[dict[str, Any]] = field(default_factory=list)
    deferred_tools: list[dict[str, Any]] = field(default_factory=list)
    required_inputs: list[str] = field(default_factory=list)
    dependency_check: dict[str, Any] = field(default_factory=dict)
    degraded_mode: dict[str, Any] = field(default_factory=dict)
    routing_decisions: list[dict[str, Any]] = field(default_factory=list)
    routing_summary: dict[str, Any] = field(default_factory=dict)
    evaluation_hints: dict[str, Any] = field(default_factory=dict)
    demo_report_sections: list[str] = field(default_factory=list)
    next_stage: str = "llm_primary_agent_brain"

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["selected_tools"] = [tool.to_dict() for tool in self.selected_tools]
        return payload
