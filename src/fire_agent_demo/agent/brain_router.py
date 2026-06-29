from __future__ import annotations

from typing import Any

from fire_agent_demo.agent.brain import run_agent_brain
from fire_agent_demo.agent.llm_brain import run_llm_agent_brain


SUPPORTED_AGENT_BRAIN_MODES = {
    "rule_based",
    "hybrid_llm",
}


AGENT_BRAIN_MODE_ALIASES = {
    "rule": "rule_based",
    "rules": "rule_based",
    "deterministic": "rule_based",
    "deterministic_rule_based": "rule_based",
    "rule_based": "rule_based",
    "baseline": "rule_based",
    "llm": "hybrid_llm",
    "hybrid": "hybrid_llm",
    "llm_hybrid": "hybrid_llm",
    "hybrid_llm": "hybrid_llm",
    "llm_agent_brain": "hybrid_llm",
}


def normalize_agent_brain_mode(mode: str | None) -> str:
    if mode is None:
        return "rule_based"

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
    mode: str = "rule_based",
    enable_llm: bool = True,
) -> dict[str, Any]:
    """Run Agent Brain by selected mode.

    Modes:
    - rule_based:
        Use the deterministic Agent Brain v1 directly.

    - hybrid_llm:
        First run deterministic Agent Brain v1 as baseline, then call
        LLM Agent Brain v2 to attach an `llm_analysis` block.

    The hybrid mode keeps candidate_actions, blocked_actions, and
    missing_confirmations compatible with the existing Safety Checker.
    """
    normalized_mode = normalize_agent_brain_mode(mode)

    if normalized_mode == "rule_based":
        return run_agent_brain(behavior_payload)

    if normalized_mode == "hybrid_llm":
        baseline_brain = run_agent_brain(behavior_payload)

        return run_llm_agent_brain(
            behavior_payload,
            baseline_brain=baseline_brain,
            enabled=enable_llm,
        )

    supported = ", ".join(sorted(SUPPORTED_AGENT_BRAIN_MODES))
    raise ValueError(
        f"Unsupported normalized agent brain mode: {normalized_mode!r}. "
        f"Supported modes: {supported}."
    )


class AgentBrainRouter:
    def __init__(
        self,
        *,
        mode: str = "rule_based",
        enable_llm: bool = True,
    ) -> None:
        self.mode = normalize_agent_brain_mode(mode)
        self.enable_llm = enable_llm

    def plan(self, behavior_payload: dict[str, Any]) -> dict[str, Any]:
        return run_agent_brain_with_mode(
            behavior_payload,
            mode=self.mode,
            enable_llm=self.enable_llm,
        )