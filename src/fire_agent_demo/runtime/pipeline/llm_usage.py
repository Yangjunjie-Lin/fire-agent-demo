"""Agent-Brain-only LLM usage aggregation."""

from __future__ import annotations

from typing import Any


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def aggregate_llm_usage(
    payload: dict[str, Any],
    *,
    agent_brain_mode: str,
) -> dict[str, Any]:
    agent = _dict(payload.get("agent_output"))
    usage = _dict(agent.get("llm_usage"))
    trace = [
        item
        for item in payload.get("llm_call_trace", [])
        if isinstance(item, dict)
    ]
    callers = sorted(
        {str(item.get("caller")) for item in trace if item.get("caller")}
    )
    provider_calls = sum(item.get("mode") == "llm_api" for item in trace)
    mock_calls = sum(item.get("mode") == "llm_mock" for item in trace)
    status = str(agent.get("llm_status") or "not_requested")
    failed_calls = int(
        agent_brain_mode == "llm_api"
        and status
        in {
            "failed",
            "timeout",
            "connection_error",
            "api_status_error",
            "provider_error",
            "malformed_response",
        }
    )
    return {
        "paid_api_requested": agent_brain_mode == "llm_api",
        "paid_api_call_attempted": provider_calls > 0,
        "paid_api_used": provider_calls > 0 and status == "ok",
        "agent_brain_llm_called": bool(trace),
        "llm_call_count": len(trace),
        "llm_callers": callers,
        "provider_llm_call_count": provider_calls,
        "mock_llm_call_count": mock_calls,
        "failed_llm_call_count": failed_calls,
        "token_usage": usage or None,
        "provider_model_id": agent.get("llm_model"),
        "agent_brain_llm_status": status,
        "agent_brain_fallback_used": bool(agent.get("fallback_used")),
        "agent_brain_latency_ms": float(agent.get("llm_latency_ms") or 0.0),
    }

