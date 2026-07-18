"""OpenAI-compatible transport behind the generic chat-model contract."""

from __future__ import annotations

import warnings
from collections.abc import AsyncIterator, Iterable
from typing import Any

import httpx
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
    OpenAI,
    OpenAIError,
)

from fire_agent_demo.llm.config import (
    ChatModelConfig,
    load_chat_model_config,
    network_llm_disabled_by_runtime,
)
from fire_agent_demo.llm.contracts import (
    ChatModelAPIStatusError,
    ChatModelConnectionError,
    ChatModelError,
    ChatModelResponse,
    ChatModelResponseError,
    ChatModelTimeoutError,
    redact_sensitive_text,
)
from fire_agent_demo.runtime.contracts.invariants import record_llm_call


def _request_id(value: Any) -> str | None:
    for name in ("_request_id", "request_id"):
        request_id = getattr(value, name, None)
        if request_id:
            return str(request_id)
    return None


def _normalized_error(exc: Exception, *, api_key: str) -> ChatModelError:
    request_id = _request_id(exc)
    if isinstance(exc, APITimeoutError):
        return ChatModelTimeoutError(
            "OpenAI-compatible request timed out",
            request_id=request_id,
        )
    if isinstance(exc, APIConnectionError):
        return ChatModelConnectionError(
            "OpenAI-compatible endpoint connection failed",
            request_id=request_id,
        )
    if isinstance(exc, APIStatusError):
        status_code = int(exc.status_code)
        return ChatModelAPIStatusError(
            f"OpenAI-compatible endpoint returned HTTP {status_code}",
            request_id=request_id,
            status_code=status_code,
        )
    if isinstance(exc, OpenAIError):
        return ChatModelError(
            redact_sensitive_text(
                f"OpenAI-compatible SDK error: {exc.__class__.__name__}",
                secrets=(api_key,),
            ),
            request_id=request_id,
        )
    if isinstance(exc, ChatModelError):
        return exc
    return ChatModelError(
        redact_sensitive_text(
            str(exc) or exc.__class__.__name__,
            secrets=(api_key,),
        ),
        request_id=request_id,
    )


def _usage_dict(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if hasattr(value, "model_dump"):
        dumped = value.model_dump()
        return dict(dumped) if isinstance(dumped, dict) else None
    if isinstance(value, dict):
        return dict(value)
    return None


class OpenAICompatibleChatClient:
    """Synchronous and asynchronous OpenAI Chat Completions adapter."""

    def __init__(
        self,
        config: ChatModelConfig,
        *,
        enforce_runtime_boundary: bool = True,
        sync_client: Any = None,
        async_client: Any = None,
    ) -> None:
        if enforce_runtime_boundary and network_llm_disabled_by_runtime():
            raise RuntimeError(
                "Network LLM client is disabled by the engineering E2E runtime guard"
            )
        self.config = config
        self.enforce_runtime_boundary = enforce_runtime_boundary
        timeout = httpx.Timeout(
            connect=config.connect_timeout,
            read=config.read_timeout,
            write=config.write_timeout,
            pool=config.connect_timeout,
        )
        client_args = {
            "api_key": config.api_key_value(),
            "base_url": config.base_url,
            "timeout": timeout,
            "max_retries": config.max_retries,
        }
        if config.extra_headers:
            client_args["default_headers"] = dict(config.extra_headers)
        self.client = sync_client or OpenAI(**client_args)
        self.async_client = async_client or AsyncOpenAI(**client_args)

    def _record(self, *, caller: str) -> None:
        if self.enforce_runtime_boundary:
            record_llm_call(
                caller=caller,
                mode="llm_api",
                adapter=self.config.adapter,
                provider_id=self.config.provider_id,
                model=self.config.model,
            )

    def _request_args(
        self,
        messages: list[dict[str, str]],
        *,
        stream: bool,
    ) -> dict[str, Any]:
        arguments: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "stream": stream,
        }
        if self.config.extra_body:
            arguments["extra_body"] = dict(self.config.extra_body)
        return arguments

    def _response(
        self,
        *,
        content: str,
        usage: dict[str, Any] | None,
        stream: bool,
        request_id: str | None,
        response_model: str | None,
        finish_reason: str | None,
    ) -> ChatModelResponse:
        return ChatModelResponse(
            status="ok",
            adapter=self.config.adapter,
            provider_id=self.config.provider_id,
            model=response_model or self.config.model,
            content=content,
            usage=usage,
            stream=stream,
            request_id=request_id,
            raw_metadata={
                "finish_reason": finish_reason,
                "configured_model": self.config.model,
            },
        )

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        caller: str,
    ) -> ChatModelResponse:
        self._record(caller=caller)
        try:
            if self.config.stream:
                return self._consume_stream(
                    self.client.chat.completions.create(
                        **self._request_args(messages, stream=True)
                    )
                )
            response = self.client.chat.completions.create(
                **self._request_args(messages, stream=False)
            )
            try:
                choice = response.choices[0]
                content = choice.message.content or ""
            except (AttributeError, IndexError, TypeError) as exc:
                raise ChatModelResponseError(
                    "OpenAI-compatible response is missing choices[0].message"
                ) from exc
            if not isinstance(content, str):
                raise ChatModelResponseError(
                    "OpenAI-compatible response content must be text"
                )
            return self._response(
                content=content,
                usage=_usage_dict(getattr(response, "usage", None)),
                stream=False,
                request_id=_request_id(response),
                response_model=getattr(response, "model", None),
                finish_reason=getattr(choice, "finish_reason", None),
            )
        except Exception as exc:
            normalized = _normalized_error(
                exc,
                api_key=self.config.api_key_value(),
            )
            if normalized is exc:
                raise
            raise normalized from exc

    def _consume_stream(self, events: Iterable[Any]) -> ChatModelResponse:
        chunks: list[str] = []
        usage: dict[str, Any] | None = None
        request_id: str | None = None
        response_model: str | None = None
        finish_reason: str | None = None
        event_seen = False
        for event in events:
            event_seen = True
            request_id = request_id or _request_id(event)
            response_model = response_model or getattr(event, "model", None)
            usage = _usage_dict(getattr(event, "usage", None)) or usage
            choices = getattr(event, "choices", None) or []
            if not choices:
                continue
            choice = choices[0]
            finish_reason = getattr(choice, "finish_reason", None) or finish_reason
            delta = getattr(choice, "delta", None)
            content = getattr(delta, "content", None) if delta is not None else None
            if content:
                if not isinstance(content, str):
                    raise ChatModelResponseError(
                        "OpenAI-compatible stream delta content must be text"
                    )
                chunks.append(content)
        if not event_seen:
            raise ChatModelResponseError("OpenAI-compatible stream returned no events")
        return self._response(
            content="".join(chunks),
            usage=usage,
            stream=True,
            request_id=request_id,
            response_model=response_model,
            finish_reason=finish_reason,
        )

    async def achat(
        self,
        messages: list[dict[str, str]],
        *,
        caller: str,
    ) -> ChatModelResponse:
        self._record(caller=caller)
        try:
            if self.config.stream:
                stream = await self.async_client.chat.completions.create(
                    **self._request_args(messages, stream=True)
                )
                return await self._consume_async_stream(stream)
            response = await self.async_client.chat.completions.create(
                **self._request_args(messages, stream=False)
            )
            try:
                choice = response.choices[0]
                content = choice.message.content or ""
            except (AttributeError, IndexError, TypeError) as exc:
                raise ChatModelResponseError(
                    "OpenAI-compatible response is missing choices[0].message"
                ) from exc
            if not isinstance(content, str):
                raise ChatModelResponseError(
                    "OpenAI-compatible response content must be text"
                )
            return self._response(
                content=content,
                usage=_usage_dict(getattr(response, "usage", None)),
                stream=False,
                request_id=_request_id(response),
                response_model=getattr(response, "model", None),
                finish_reason=getattr(choice, "finish_reason", None),
            )
        except Exception as exc:
            normalized = _normalized_error(
                exc,
                api_key=self.config.api_key_value(),
            )
            if normalized is exc:
                raise
            raise normalized from exc

    async def _consume_async_stream(
        self,
        events: AsyncIterator[Any],
    ) -> ChatModelResponse:
        chunks: list[str] = []
        usage: dict[str, Any] | None = None
        request_id: str | None = None
        response_model: str | None = None
        finish_reason: str | None = None
        event_seen = False
        async for event in events:
            event_seen = True
            request_id = request_id or _request_id(event)
            response_model = response_model or getattr(event, "model", None)
            usage = _usage_dict(getattr(event, "usage", None)) or usage
            choices = getattr(event, "choices", None) or []
            if not choices:
                continue
            choice = choices[0]
            finish_reason = getattr(choice, "finish_reason", None) or finish_reason
            delta = getattr(choice, "delta", None)
            content = getattr(delta, "content", None) if delta is not None else None
            if content:
                if not isinstance(content, str):
                    raise ChatModelResponseError(
                        "OpenAI-compatible stream delta content must be text"
                    )
                chunks.append(content)
        if not event_seen:
            raise ChatModelResponseError("OpenAI-compatible stream returned no events")
        return self._response(
            content="".join(chunks),
            usage=usage,
            stream=True,
            request_id=request_id,
            response_model=response_model,
            finish_reason=finish_reason,
        )


class MockChatModelClient:
    """Offline generic mock used for factory and transport contract tests."""

    def __init__(self, config: ChatModelConfig) -> None:
        self.config = config

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        caller: str,
    ) -> ChatModelResponse:
        del messages, caller
        return ChatModelResponse(
            status="ok",
            adapter="mock",
            provider_id=self.config.provider_id,
            model=self.config.model,
            content=str(self.config.extra_body.get("mock_content") or ""),
            usage=None,
            stream=False,
            raw_metadata={"offline": True},
        )

    async def achat(
        self,
        messages: list[dict[str, str]],
        *,
        caller: str,
    ) -> ChatModelResponse:
        return self.chat(messages, caller=caller)


# Deprecated import compatibility only. Production code must use the generic names.
LLMConfig = ChatModelConfig
SiliconFlowLLMClient = OpenAICompatibleChatClient


def load_llm_config_from_env(*, runtime_config: Any = None) -> ChatModelConfig | None:
    """Deprecated function name retained for one migration cycle."""

    warnings.warn(
        "load_llm_config_from_env is deprecated; use load_chat_model_config",
        DeprecationWarning,
        stacklevel=2,
    )
    return load_chat_model_config(runtime_config=runtime_config)


__all__ = [
    "LLMConfig",
    "MockChatModelClient",
    "OpenAICompatibleChatClient",
    "SiliconFlowLLMClient",
    "load_llm_config_from_env",
]
