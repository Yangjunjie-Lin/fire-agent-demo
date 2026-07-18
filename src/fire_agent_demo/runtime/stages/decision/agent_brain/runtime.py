"""Single configuration entry for deterministic or LLM-backed Agent Brain."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.decision.agent_brain.catalog import build_decision_envelope
from fire_agent_demo.runtime.stages.decision.agent_brain.service import run_agent_brain
from fire_agent_demo.runtime.stages.decision.agent_brain.llm_adapter import run_llm_agent_brain


SUPPORTED_AGENT_BRAIN_MODES = frozenset(
    {"deterministic", "llm_mock", "llm_api"}
)


def validate_agent_brain_mode(mode: str) -> str:
    normalized = str(mode or "").strip().lower()
    if normalized not in SUPPORTED_AGENT_BRAIN_MODES:
        allowed = ", ".join(sorted(SUPPORTED_AGENT_BRAIN_MODES))
        raise ValueError(
            f"unsupported agent_brain_mode {mode!r}; expected one of: {allowed}"
        )
    return normalized


def resolve_agent_brain_mode(
    requested_mode: str | None,
    *,
    runtime_config: Any = None,
) -> tuple[str, str]:
    """Resolve request override > runtime default > deterministic."""

    if requested_mode is not None and str(requested_mode).strip():
        return validate_agent_brain_mode(requested_mode), "request"
    agent_config = getattr(runtime_config, "agent_brain", None)
    runtime_default = getattr(agent_config, "default_mode", None)
    if runtime_default is not None and str(runtime_default).strip():
        return validate_agent_brain_mode(str(runtime_default)), "runtime_default"
    return "deterministic", "system_default"


def run_agent_brain_with_mode(
    behavior_payload: dict[str, Any],
    *,
    agent_brain_mode: str = "deterministic",
    risk_assessment: dict[str, Any] | None = None,
    evidence_registry: dict[str, Any] | None = None,
    runtime_config: Any = None,
) -> dict[str, Any]:
    mode = validate_agent_brain_mode(agent_brain_mode)
    baseline = run_agent_brain(
        behavior_payload,
        risk_assessment=risk_assessment,
        evidence_registry=evidence_registry,
    )
    if mode == "deterministic":
        envelope = build_decision_envelope(
            behavior_payload=behavior_payload,
            deterministic_brain=baseline,
        )
        result = dict(baseline)
        result.update(
            {
                "stage": "constrained_agent_brain_v3",
                "mode": "deterministic",
                "agent_brain_mode": mode,
                "decision_source": "deterministic",
                "action_catalog": envelope["action_catalog"],
                "decision_envelope": envelope,
                "llm_status": "not_requested",
                "llm_validation_status": "not_run",
                "llm_adapter": None,
                "llm_provider": None,
                "llm_model": None,
                "llm_configuration_source": "not_requested",
                "llm_stream": False,
                "llm_max_retries": 0,
                "llm_usage": None,
                "llm_latency_ms": 0.0,
                "fallback_used": False,
                "real_world_execution_allowed": False,
            }
        )
    else:
        result = run_llm_agent_brain(
            behavior_payload,
            baseline_brain=baseline,
            runtime_mode="mock" if mode == "llm_mock" else "api",
            runtime_config=runtime_config,
        )
        result["agent_brain_mode"] = mode
    if risk_assessment is not None:
        result["risk_assessment"] = risk_assessment
        result["risk_assessment_injected"] = True
    if evidence_registry is not None:
        result["evidence_registry"] = evidence_registry
    # The Agent Brain proposes catalog-bounded candidates. ESCP alone owns
    # deterministic plan generation, verification, selection, and the handoff
    # to the Safety Checker.
    result["decision_context_source"] = "rule_evidence_state_fusion"
    result["planning_authority"] = "escp"
    result["next_stage"] = "escp"
    return result


class AgentBrainRouter:
    def __init__(self, *, agent_brain_mode: str = "deterministic") -> None:
        self.agent_brain_mode = validate_agent_brain_mode(agent_brain_mode)

    def plan(
        self,
        behavior_payload: dict[str, Any],
        *,
        risk_assessment: dict[str, Any] | None = None,
        evidence_registry: dict[str, Any] | None = None,
        runtime_config: Any = None,
    ) -> dict[str, Any]:
        return run_agent_brain_with_mode(
            behavior_payload,
            agent_brain_mode=self.agent_brain_mode,
            risk_assessment=risk_assessment,
            evidence_registry=evidence_registry,
            runtime_config=runtime_config,
        )

