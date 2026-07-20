"""Fail-closed merge of a validated model decision into deterministic state."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from fire_agent_demo.runtime.stages.decision.agent_brain.validator import ValidatedAgentDecision


def merge_validated_decision(
    *,
    deterministic_brain: dict[str, Any],
    envelope: dict[str, Any],
    decision: ValidatedAgentDecision,
) -> dict[str, Any]:
    """Copy catalog definitions and add only validated model-owned annotations."""

    payload = decision.payload
    catalog = {
        str(item["action_id"]): item
        for item in envelope["action_catalog"]
        if isinstance(item, dict) and item.get("action_id")
    }
    candidates: list[dict[str, Any]] = []
    for selected in sorted(payload["selected_actions"], key=lambda item: item["priority"]):
        action = deepcopy(catalog[selected["action_id"]])
        action["deterministic_priority"] = action.get("priority")
        action["priority"] = selected["priority"]
        action["constrained_reasoning"] = selected["reasoning"]
        action["supporting_rule_ids"] = list(selected["supporting_rule_ids"])
        action["supporting_evidence_chunk_ids"] = list(
            selected["supporting_evidence_chunk_ids"]
        )
        action["supporting_state_ids"] = list(selected["supporting_state_ids"])
        action["requires_human_confirmation"] = bool(
            action.get("requires_human_confirmation")
            or selected["requires_human_confirmation"]
        )
        action["real_world_execution"] = False
        candidates.append(action)

    merged = deepcopy(deterministic_brain)
    merged.update(
        {
            "stage": "constrained_agent_brain_v3",
            "mode": "constrained_action_selection",
            "decision_source": "validated_llm_decision",
            "candidate_actions": candidates,
            "blocked_actions": deepcopy(
                envelope.get("mandatory_blocked_actions", [])
            ),
            "missing_confirmations": deepcopy(
                deterministic_brain.get("missing_confirmations", [])
            ),
            # Structured incident facts remain owned by the deterministic
            # Agent Brain. Model prose is retained separately for audit and
            # research analysis, never as an input to downstream safety gates.
            "situation_summary": deepcopy(
                deterministic_brain.get("situation_summary", {})
            ),
            "llm_situation_assessment": deepcopy(
                payload["situation_assessment"]
            ),
            "additional_uncertainties": deepcopy(
                payload["additional_uncertainties"]
            ),
            "evidence_gaps": deepcopy(payload["evidence_gaps"]),
            "global_reasoning_summary": payload["global_reasoning_summary"],
            "action_catalog": deepcopy(envelope["action_catalog"]),
            "decision_envelope": deepcopy(envelope),
            "llm_validation_status": "passed",
            "fallback_used": False,
            "real_world_execution_allowed": False,
        }
    )
    return merged


def deterministic_fallback(
    deterministic_brain: dict[str, Any],
    *,
    envelope: dict[str, Any],
    reason: str,
    llm_status: str,
    adapter: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    configuration_source: str = "unconfigured",
    stream: bool = False,
    max_retries: int = 0,
    usage: dict[str, Any] | None = None,
    latency_ms: float = 0.0,
    provider_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = deepcopy(deterministic_brain)
    result.update(
        {
            "stage": "constrained_agent_brain_v3",
            "mode": "deterministic_fallback",
            "decision_source": "deterministic_fallback",
            "action_catalog": deepcopy(envelope.get("action_catalog", [])),
            "decision_envelope": deepcopy(envelope),
            "llm_status": llm_status,
            "llm_validation_status": "failed",
            "fallback_used": True,
            "llm_error_reason": reason,
            "llm_adapter": adapter,
            "llm_provider": provider,
            "llm_model": model,
            "llm_configuration_source": configuration_source,
            "llm_stream": bool(stream),
            "llm_max_retries": int(max_retries),
            "llm_usage": usage,
            "llm_latency_ms": round(float(latency_ms), 3),
            "llm_provider_metadata": deepcopy(provider_metadata or {}),
            "real_world_execution_allowed": False,
        }
    )
    return result


__all__ = ["deterministic_fallback", "merge_validated_decision"]
