from __future__ import annotations

from typing import Any

from fire_agent_demo.agent.brain import run_agent_brain
from fire_agent_demo.agent.llm_brain import run_llm_agent_brain


SUPPORTED_AGENT_BRAIN_MODES = {"llm_primary"}

AGENT_BRAIN_MODE_ALIASES = {
    "llm": "llm_primary",
    "llm_primary": "llm_primary",
    "primary_llm": "llm_primary",
    "agent_llm": "llm_primary",
    "llm_agent_brain": "llm_primary",
}


def _supported_modes_message() -> str:
    modes = ", ".join(sorted(SUPPORTED_AGENT_BRAIN_MODES))
    aliases = ", ".join(sorted(AGENT_BRAIN_MODE_ALIASES))
    return f"Supported modes: {modes}. Supported aliases: {aliases}."


def normalize_agent_brain_mode(mode: str | None) -> str:
    if mode is None:
        return "llm_primary"

    normalized = mode.strip().lower().replace("-", "_")

    if normalized in AGENT_BRAIN_MODE_ALIASES:
        return AGENT_BRAIN_MODE_ALIASES[normalized]

    if normalized in SUPPORTED_AGENT_BRAIN_MODES:
        return normalized

    raise ValueError(
        f"Unsupported agent brain mode: {mode!r}. {_supported_modes_message()}"
    )


def run_agent_brain_with_mode(
    behavior_payload: dict[str, Any],
    *,
    mode: str = "llm_primary",
    enable_llm: bool = True,
    llm_runtime_mode: str | None = None,
    risk_assessment: dict[str, Any] | None = None,
    evidence_registry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the LLM-primary reasoning path."""
    normalized_mode = normalize_agent_brain_mode(mode)

    if normalized_mode != "llm_primary":
        raise ValueError(
            f"Unsupported agent brain mode: {normalized_mode!r}. "
            f"{_supported_modes_message()}"
        )

    safety_scaffold = run_agent_brain(
        behavior_payload,
        risk_assessment=risk_assessment,
        evidence_registry=evidence_registry,
    )
    # Honor enable_llm so offline/mock/eval paths never call paid APIs.
    resolved_runtime_mode = (
        str(llm_runtime_mode).strip().lower()
        if llm_runtime_mode is not None
        else ("api" if enable_llm else "off")
    )
    if resolved_runtime_mode not in {"off", "mock", "api"}:
        raise ValueError(
            f"Unsupported Agent Brain LLM runtime mode: {llm_runtime_mode!r}"
        )
    result = run_llm_agent_brain(
        behavior_payload,
        baseline_brain=safety_scaffold,
        runtime_mode=resolved_runtime_mode,
    )
    result["llm_primary_enabled_by_default"] = True
    result["llm_enable_flag_received"] = bool(enable_llm)
    result["llm_runtime_mode"] = resolved_runtime_mode
    result["llm_actually_enabled"] = resolved_runtime_mode != "off"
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
        llm_runtime_mode: str | None = None,
    ) -> None:
        self.mode = normalize_agent_brain_mode(mode)
        self.enable_llm = enable_llm
        self.llm_runtime_mode = llm_runtime_mode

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
            llm_runtime_mode=self.llm_runtime_mode,
            risk_assessment=risk_assessment,
            evidence_registry=evidence_registry,
        )
