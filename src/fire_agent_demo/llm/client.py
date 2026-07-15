from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from openai import OpenAI

from fire_agent_demo.llm_boundary import record_llm_call


try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None


REPO_ROOT = Path(__file__).resolve().parents[3]

if load_dotenv is not None:
    load_dotenv(REPO_ROOT / ".env", override=False)


DEFAULT_SILICONFLOW_BASE_URL = "https://api.siliconflow.cn/v1"
DEFAULT_SILICONFLOW_MODEL = "deepseek-ai/DeepSeek-R1-0528-Qwen3-8B"
_E2E_RUNTIME_GUARD_ENV = "FIRE_AGENT_E2E_NETWORK_LLM_DISABLED"


@dataclass(frozen=True)
class LLMConfig:
    api_key: str
    base_url: str = DEFAULT_SILICONFLOW_BASE_URL
    model: str = DEFAULT_SILICONFLOW_MODEL
    temperature: float = 0.2
    max_tokens: int = 1200
    connect_timeout: float = 10.0
    read_timeout: float = 120.0
    write_timeout: float = 20.0
    stream: bool = False
    enable_thinking: bool | None = None
    thinking_budget: int | None = None


def _get_bool_env(name: str) -> bool | None:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return None

    value = value.strip().lower()

    if value in {"1", "true", "yes", "y", "on"}:
        return True

    if value in {"0", "false", "no", "n", "off"}:
        return False

    raise ValueError(f"{name} must be true/false, got: {value}")


def network_llm_disabled_by_runtime() -> bool:
    """Return whether the engineering E2E runtime forbids network LLM use."""

    value = os.getenv(_E2E_RUNTIME_GUARD_ENV, "")
    return value.strip().lower() in {"1", "true", "yes", "on"}


def load_llm_config_from_env(*, runtime_config: Any = None) -> LLMConfig | None:
    if network_llm_disabled_by_runtime():
        return None

    api_key = os.getenv("SILICONFLOW_API_KEY") or os.getenv("LLM_API_KEY")
    if not api_key:
        return None

    api_key = api_key.strip()

    try:
        api_key.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError(
            "SILICONFLOW_API_KEY / LLM_API_KEY contains non-ASCII characters. "
            "Please use the real API key, not a placeholder such as '你的key'."
        ) from exc

    thinking_budget_value = os.getenv("LLM_THINKING_BUDGET")
    thinking_budget = (
        int(thinking_budget_value)
        if thinking_budget_value not in (None, "")
        else None
    )

    agent_config = getattr(runtime_config, "agent_brain", None)
    return LLMConfig(
        api_key=api_key,
        base_url=os.getenv("SILICONFLOW_BASE_URL", DEFAULT_SILICONFLOW_BASE_URL),
        model=str(
            getattr(agent_config, "model", None)
            or os.getenv("SILICONFLOW_MODEL", DEFAULT_SILICONFLOW_MODEL)
        ),
        temperature=float(
            getattr(agent_config, "temperature", None)
            if agent_config is not None
            else os.getenv("LLM_TEMPERATURE", "0.0")
        ),
        max_tokens=int(
            getattr(agent_config, "max_tokens", None)
            if agent_config is not None
            else os.getenv("LLM_MAX_TOKENS", "1200")
        ),
        connect_timeout=float(os.getenv("LLM_CONNECT_TIMEOUT_SECONDS", "10")),
        read_timeout=float(
            getattr(agent_config, "timeout_seconds", None)
            if agent_config is not None
            else os.getenv("LLM_READ_TIMEOUT_SECONDS", "120")
        ),
        write_timeout=float(os.getenv("LLM_WRITE_TIMEOUT_SECONDS", "20")),
        stream=bool(int(os.getenv("LLM_STREAM", "0"))),
        enable_thinking=_get_bool_env("LLM_ENABLE_THINKING"),
        thinking_budget=thinking_budget,
    )


class SiliconFlowLLMClient:
    def __init__(self, config: LLMConfig) -> None:
        if network_llm_disabled_by_runtime():
            raise RuntimeError(
                "Network LLM client is disabled by the engineering E2E runtime guard"
            )

        self.config = config

        timeout = httpx.Timeout(
            connect=config.connect_timeout,
            read=config.read_timeout,
            write=config.write_timeout,
            pool=config.connect_timeout,
        )

        self.client = OpenAI(
            api_key=config.api_key,
            base_url=config.base_url,
            timeout=timeout,
            max_retries=0,
        )

    def _extra_body(self) -> dict[str, Any]:
        extra_body: dict[str, Any] = {}

        if self.config.enable_thinking is not None:
            extra_body["enable_thinking"] = self.config.enable_thinking

        if self.config.thinking_budget is not None:
            extra_body["thinking_budget"] = self.config.thinking_budget

        return extra_body

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        caller: str,
    ) -> dict[str, Any]:
        record_llm_call(
            caller=caller,
            mode="llm_api",
            provider="siliconflow",
            model=self.config.model,
        )
        extra_body = self._extra_body()

        if self.config.stream:
            chunks: list[str] = []

            stream = self.client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                stream=True,
                extra_body=extra_body or None,
            )

            for event in stream:
                delta = event.choices[0].delta
                if delta and delta.content:
                    print(delta.content, end="", flush=True)
                    chunks.append(delta.content)

            print()

            return {
                "status": "ok",
                "provider": "siliconflow",
                "model": self.config.model,
                "content": "".join(chunks),
                "usage": None,
                "stream": True,
            }

        response = self.client.chat.completions.create(
            model=self.config.model,
            messages=messages,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
            extra_body=extra_body or None,
        )

        content = response.choices[0].message.content or ""

        return {
            "status": "ok",
            "provider": "siliconflow",
            "model": self.config.model,
            "content": content,
            "usage": response.usage.model_dump() if response.usage else None,
            "stream": False,
        }
