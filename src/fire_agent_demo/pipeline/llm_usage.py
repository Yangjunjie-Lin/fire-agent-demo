"""Pipeline-level LLM usage aggregation (provider vs mock)."""

from __future__ import annotations

from typing import Any


def _safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def aggregate_llm_usage(
    payload: dict[str, Any],
    *,
    input_llm_mode: str,
    agent_llm_mode: str,
) -> dict[str, Any]:
    semantic = _safe_dict(payload.get("semantic_adapter"))
    agent = _safe_dict(payload.get("agent_output") or payload.get("agent_brain"))
    llm_usage = _safe_dict(agent.get("llm_usage"))
    token_usage = _safe_dict(llm_usage.get("usage", llm_usage))

    input_effective = str(semantic.get("effective_input_llm_mode") or "off")
    input_called = input_llm_mode != "off" and input_effective != "off"
    agent_called = agent_llm_mode != "off" and bool(
        agent.get("llm_actually_enabled") or agent.get("llm_enable_flag_received")
    )

    provider = int(
        llm_usage.get("provider_calls")
        or llm_usage.get("provider_llm_calls")
        or 0
    )
    mock = int(llm_usage.get("mock_calls") or llm_usage.get("mock_llm_calls") or 0)
    failed = int(llm_usage.get("failed_calls") or llm_usage.get("failed_llm_calls") or 0)

    if agent_llm_mode == "api" and agent_called and provider == 0:
        # Count explicit provider call_count only when mode is api.
        provider = int(llm_usage.get("call_count") or token_usage.get("call_count") or 0)
    if agent_llm_mode == "mock" and agent_called and mock == 0:
        mock = int(llm_usage.get("call_count") or token_usage.get("call_count") or 1)
    if agent_llm_mode == "off":
        provider = 0
        # do not invent mock calls for off mode
    if input_llm_mode == "mock" and input_called:
        mock = max(mock, 1)
    if input_llm_mode == "api" and input_called:
        provider = max(provider, 1)
    if agent_llm_mode != "api" and input_llm_mode != "api":
        provider = 0

    paid_requested = "api" in {input_llm_mode, agent_llm_mode}
    return {
        "paid_api_requested": paid_requested,
        "paid_api_call_attempted": paid_requested and (provider > 0 or failed > 0),
        "paid_api_used": provider > 0,
        "input_llm_called": bool(input_called),
        "agent_llm_called": bool(agent_called),
        "provider_llm_call_count": provider,
        "mock_llm_call_count": mock,
        "failed_llm_call_count": failed,
        "token_usage": token_usage or None,
        "provider_model_id": llm_usage.get("model") or semantic.get("provider_model_id"),
    }
