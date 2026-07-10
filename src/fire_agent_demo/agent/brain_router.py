from __future__ import annotations

from typing import Any

from fire_agent_demo.agent.brain import run_agent_brain
from fire_agent_demo.agent.llm_brain import run_llm_agent_brain


SUPPORTED_AGENT_BRAIN_MODES = {"llm_primary"}

AGENT_BRAIN_MODE_ALIASES = {
    "llm": "llm_primary",
    "hybrid": "llm_primary",
    "llm_hybrid": "llm_primary",
    "hybrid_llm": "llm_primary",
    "llm_agent_brain": "llm_primary",
    "llm_primary": "llm_primary",
    "primary_llm": "llm_primary",
    "agent_llm": "llm_primary",
    "rule": "llm_primary",
    "rules": "llm_primary",
    "rule_based": "llm_primary",
    "baseline": "llm_primary",
    "deterministic": "llm_primary",
    "deterministic_rule_based": "llm_primary",
}


def normalize_agent_brain_mode(mode: str | None) -> str:
    if mode is None:
        return "llm_primary"

    normalized = mode.strip().lower().replace("-", "_")

    if normalized in AGENT_BRAIN_MODE_ALIASES:
        return AGENT_BRAIN_MODE_ALIASES[normalized]

    if normalized in SUPPORTED_AGENT_BRAIN_MODES:
        return normalized

    supported = ", ".join(sorted(SUPPORTED_AGENT_BRAIN_MODES))
    raise ValueError(
        f"Unsupported agent brain mode: {mode!r}. "
        f"Supported modes: {supported}."
    )


def run_agent_brain_with_mode(
    behavior_payload: dict[str, Any],
    *,
    mode: str = "llm_primary",
    enable_llm: bool = True,
    risk_assessment: dict[str, Any] | None = None,
    evidence_registry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the LLM-primary reasoning path."""
    normalized_mode = normalize_agent_brain_mode(mode)

    if normalized_mode != "llm_primary":
        supported = ", ".join(sorted(SUPPORTED_AGENT_BRAIN_MODES))
        raise ValueError(
            f"Unsupported normalized agent brain mode: {normalized_mode!r}. "
            f"Supported modes: {supported}."
        )

    safety_scaffold = run_agent_brain(
        behavior_payload,
        risk_assessment=risk_assessment,
        evidence_registry=evidence_registry,
    )
    # Honor enable_llm so offline/mock/eval paths never call paid APIs.
    result = run_llm_agent_brain(
        behavior_payload,
        baseline_brain=safety_scaffold,
        enabled=bool(enable_llm),
    )
    result["llm_primary_enabled_by_default"] = True
    result["llm_enable_flag_received"] = bool(enable_llm)
    result["llm_actually_enabled"] = bool(enable_llm)
    if risk_assessment is not None and isinstance(result, dict):
        result["risk_assessment"] = risk_assessment
        result["risk_assessment_injected"] = True
    return result


class AgentBrainRouter:
    def __init__(
        self,
        *,
        mode: str = "llm_primary",
        enable_llm: bool = True,
    ) -> None:
        self.mode = normalize_agent_brain_mode(mode)
        self.enable_llm = enable_llm

    def plan(
        self,
        behavior_payload: dict[str, Any],
        *,
        risk_assessment: dict[str, Any] | None = None,
        evidence_registry: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return run_agent_brain_with_mode(
            behavior_payload,
            mode=self.mode,
            enable_llm=self.enable_llm,
            risk_assessment=risk_assessment,
            evidence_registry=evidence_registry,
        )
