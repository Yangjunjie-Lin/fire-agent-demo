"""Typed runtime configuration models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Mapping


@dataclass(frozen=True, slots=True)
class RetrievalConfig:
    rule_top_k: int = 5
    evidence_top_k: int = 5
    minimum_evidence_score: float = 2
    vector_score_scale: float = 20.0
    graph_expansion_score: float = 0.5
    max_graph_score_per_chunk: float = 4.0
    max_graph_expansion_per_entity: int = 8
    max_graph_paths_per_chunk: int = 3
    max_triples_per_chunk: int = 3
    dense_provider: str = "disabled"
    reranker_provider: str = "disabled"
    provider_seed: int = 0


@dataclass(frozen=True, slots=True)
class RiskConfig:
    life_safety_weight: float = 0.35
    rule_severity_weight: float = 0.25
    dynamic_hazard_weight: float = 0.25
    resource_constraint_weight: float = 0.15
    evidence_support_weight: float = 0.30
    dynamic_state_confidence_weight: float = 0.25
    freshness_weight: float = 0.25
    human_confirmation_weight: float = 0.20
    low_threshold: float = 0.30
    medium_threshold: float = 0.55
    high_threshold: float = 0.75
    confidence_high_threshold: float = 0.75
    confidence_medium_threshold: float = 0.50
    confidence_low_threshold: float = 0.25

    def risk_weights(self) -> dict[str, float]:
        return {
            "life_safety": self.life_safety_weight,
            "rule_severity": self.rule_severity_weight,
            "dynamic_hazard": self.dynamic_hazard_weight,
            "resource_constraint": self.resource_constraint_weight,
        }

    def confidence_weights(self) -> dict[str, float]:
        return {
            "evidence_support": self.evidence_support_weight,
            "dynamic_state_confidence": self.dynamic_state_confidence_weight,
            "freshness": self.freshness_weight,
            "human_confirmation": self.human_confirmation_weight,
        }

    def risk_level_thresholds(self) -> tuple[tuple[float, str], ...]:
        return (
            (self.high_threshold, "critical"),
            (self.medium_threshold, "high"),
            (self.low_threshold, "medium"),
            (0.0, "low"),
        )

    def confidence_level_thresholds(self) -> tuple[tuple[float, str], ...]:
        return (
            (self.confidence_high_threshold, "high"),
            (self.confidence_medium_threshold, "medium"),
            (self.confidence_low_threshold, "low"),
            (0.0, "very_low"),
        )


@dataclass(frozen=True, slots=True)
class SafeRouterConfig:
    parse_confidence_degraded_threshold: float = 0.78
    evidence_required_threshold: float = 0.5
    dynamic_state_threshold: float = 0.5


@dataclass(frozen=True, slots=True)
class AgentBrainConfig:
    default_mode: str = "deterministic"
    adapter: str = "openai_compatible"
    provider_id: str = ""
    base_url: str = ""
    model: str = ""
    timeout_seconds: float = 120.0
    max_tokens: int = 1200
    temperature: float = 0.2
    max_retries: int = 0
    stream: bool = False
    reasoning_effort: str | None = None
    store: bool = False
    max_completion_tokens: int | None = None
    token_limit_parameter: str = "auto"
    request_protocol: str = "chat_completions"
    capability_profile_id: str | None = None
    reasoning_effort_binding: str | None = None
    supports_store: bool | None = None
    temperature_supported: bool | None = None
    extra_headers: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class SafetyConfig:
    evidence_insufficiency_threshold: float = 0.35
    hitl_escalation_threshold: float = 0.55
    final_release_threshold: float = 0.50


@dataclass(frozen=True, slots=True)
class ExecutionConfig:
    deterministic_seed: int = 20260710
    real_world_execution_allowed: bool = False
    allow_persist: bool = False


@dataclass(frozen=True, slots=True)
class StageTimeoutConfig:
    input_canonicalizer: float = 5.0
    incident_parsing: float = 5.0
    safe_router: float = 5.0
    module_execution: float = 60.0
    risk_assessment: float = 10.0
    agent_brain: float = 125.0
    safety_checker: float = 10.0
    hitl_gate: float = 10.0
    composer: float = 10.0
    final_gate: float = 10.0

    def to_dict(self) -> dict[str, float]:
        return {key: float(value) for key, value in asdict(self).items()}


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    schema_version: str
    config_id: str
    retrieval: RetrievalConfig
    risk: RiskConfig
    safe_router: SafeRouterConfig
    agent_brain: AgentBrainConfig
    safety: SafetyConfig
    execution: ExecutionConfig
    stage_timeouts: StageTimeoutConfig = field(default_factory=StageTimeoutConfig)
    description: str = ""

    def to_resolved_dict(self) -> dict[str, Any]:
        """Return a plain dict suitable for canonical JSON fingerprinting."""
        return asdict(self)

    @classmethod
    def from_mapping(cls, payload: Mapping[str, Any]) -> RuntimeConfig:
        retrieval = payload.get("retrieval") or {}
        risk = payload.get("risk") or {}
        safe_router = payload.get("safe_router") or {}
        agent_brain = payload.get("agent_brain") or {}
        safety = payload.get("safety") or {}
        execution = payload.get("execution") or {}
        stage_timeouts = payload.get("stage_timeouts") or {}
        return cls(
            schema_version=str(payload["schema_version"]),
            config_id=str(payload["config_id"]),
            description=str(payload.get("description") or ""),
            retrieval=RetrievalConfig(**dict(retrieval)),
            risk=RiskConfig(**dict(risk)),
            safe_router=SafeRouterConfig(**dict(safe_router)),
            agent_brain=AgentBrainConfig(**dict(agent_brain)),
            safety=SafetyConfig(**dict(safety)),
            execution=ExecutionConfig(**dict(execution)),
            stage_timeouts=StageTimeoutConfig(**dict(stage_timeouts)),
        )
