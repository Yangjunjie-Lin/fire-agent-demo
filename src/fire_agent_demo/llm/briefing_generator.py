from __future__ import annotations

from typing import Any

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAIError

from fire_agent_demo.llm.client import SiliconFlowLLMClient, load_llm_config_from_env
from fire_agent_demo.llm.prompts import (
    build_llm_briefing_messages,
    normalize_output_language,
)


def _fallback_message() -> str:
    return "Use deterministic final_response_composer.display_text."


def generate_llm_briefing(
    pipeline_result: dict[str, Any],
    *,
    enabled: bool = True,
    output_language: str = "zh-CN",
) -> dict[str, Any]:
    normalized_language = normalize_output_language(output_language)

    if not enabled:
        return {
            "status": "skipped",
            "reason": "LLM briefing disabled.",
            "content": None,
            "output_language": normalized_language,
        }

    try:
        config = load_llm_config_from_env()
    except Exception as exc:
        return {
            "status": "failed",
            "reason": f"Invalid LLM environment config: {exc}",
            "content": None,
            "output_language": normalized_language,
            "fallback": _fallback_message(),
        }

    if config is None:
        return {
            "status": "skipped",
            "reason": "Missing SILICONFLOW_API_KEY or LLM_API_KEY.",
            "content": None,
            "output_language": normalized_language,
        }

    final_response = pipeline_result.get("final_response_composer", {})
    if isinstance(final_response, dict):
        real_execution_allowed = final_response.get("real_world_execution_allowed")
        if real_execution_allowed is True:
            return {
                "status": "blocked",
                "reason": "Unexpected real_world_execution_allowed=True.",
                "content": None,
                "output_language": normalized_language,
            }

    try:
        client = SiliconFlowLLMClient(config)
        messages = build_llm_briefing_messages(
            pipeline_result,
            output_language=normalized_language,
        )
        response = client.chat(messages)

        return {
            "status": "ok",
            "provider": response["provider"],
            "model": response["model"],
            "content": response["content"],
            "usage": response.get("usage"),
            "stream": response.get("stream", False),
            "output_language": normalized_language,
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
            "output_language": normalized_language,
            "fallback": _fallback_message(),
        }

    except APIConnectionError as exc:
        return {
            "status": "connection_error",
            "reason": str(exc),
            "content": None,
            "output_language": normalized_language,
            "fallback": _fallback_message(),
        }

    except APIStatusError as exc:
        return {
            "status": "api_status_error",
            "reason": f"HTTP {exc.status_code}: {exc.response.text}",
            "content": None,
            "output_language": normalized_language,
            "fallback": _fallback_message(),
        }

    except OpenAIError as exc:
        return {
            "status": "openai_sdk_error",
            "reason": str(exc),
            "content": None,
            "output_language": normalized_language,
            "fallback": _fallback_message(),
        }

    except Exception as exc:
        return {
            "status": "failed",
            "reason": str(exc),
            "content": None,
            "output_language": normalized_language,
            "fallback": _fallback_message(),
        }
