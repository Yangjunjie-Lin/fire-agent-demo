from __future__ import annotations

from typing import Any

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAIError

from fire_agent_demo.llm.client import SiliconFlowLLMClient, load_llm_config_from_env
from fire_agent_demo.llm.prompts import build_llm_briefing_messages


def generate_llm_briefing(
    pipeline_result: dict[str, Any],
    *,
    enabled: bool = True,
) -> dict[str, Any]:
    if not enabled:
        return {
            "status": "skipped",
            "reason": "LLM briefing disabled.",
            "content": None,
        }

    try:
        config = load_llm_config_from_env()
    except Exception as exc:
        return {
            "status": "failed",
            "reason": f"Invalid LLM environment config: {exc}",
            "content": None,
            "fallback": "Use deterministic final_response_composer.display_text.",
        }

    if config is None:
        return {
            "status": "skipped",
            "reason": "Missing SILICONFLOW_API_KEY or LLM_API_KEY.",
            "content": None,
        }

    final_response = pipeline_result.get("final_response_composer", {})
    if isinstance(final_response, dict):
        real_execution_allowed = final_response.get("real_world_execution_allowed")
        if real_execution_allowed is True:
            return {
                "status": "blocked",
                "reason": "Unexpected real_world_execution_allowed=True.",
                "content": None,
            }

    try:
        client = SiliconFlowLLMClient(config)
        messages = build_llm_briefing_messages(pipeline_result)
        response = client.chat(messages)

        return {
            "status": "ok",
            "provider": response["provider"],
            "model": response["model"],
            "content": response["content"],
            "usage": response.get("usage"),
            "stream": response.get("stream", False),
            "safety_note": (
                "LLM output is an auxiliary briefing only. It does not authorize "
                "real-world emergency execution."
            ),
        }

    except APITimeoutError as exc:
        return {
            "status": "timeout",
            "reason": str(exc),
            "content": None,
            "fallback": "Use deterministic final_response_composer.display_text.",
        }

    except APIConnectionError as exc:
        return {
            "status": "connection_error",
            "reason": str(exc),
            "content": None,
            "fallback": "Use deterministic final_response_composer.display_text.",
        }

    except APIStatusError as exc:
        return {
            "status": "api_status_error",
            "reason": f"HTTP {exc.status_code}: {exc.response.text}",
            "content": None,
            "fallback": "Use deterministic final_response_composer.display_text.",
        }

    except OpenAIError as exc:
        return {
            "status": "openai_sdk_error",
            "reason": str(exc),
            "content": None,
            "fallback": "Use deterministic final_response_composer.display_text.",
        }

    except Exception as exc:
        return {
            "status": "failed",
            "reason": str(exc),
            "content": None,
            "fallback": "Use deterministic final_response_composer.display_text.",
        }