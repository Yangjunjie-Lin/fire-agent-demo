"""Single configuration entry for deterministic or LLM-backed Agent Brain."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.agent.brain import run_agent_brain
from fire_agent_demo.agent.llm_brain import run_llm_agent_brain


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
        result = dict(baseline)
        result.update(
            {
                "stage": "agent_brain_v2",
                "mode": "deterministic_fallback",
                "agent_brain_mode": mode,
                "llm_status": "not_requested",
                "llm_provider": None,
                "llm_model": None,
                "llm_usage": None,
                "llm_latency_ms": 0.0,
                "fallback_used": False,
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

