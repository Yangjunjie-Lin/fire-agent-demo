"""OpenAI-compatible transport behind the generic chat-model contract."""

from __future__ import annotations

import warnings
import time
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

from fire_agent_demo.shared.llm.config import (
    ChatModelConfig,
    load_chat_model_config,
    network_llm_disabled_by_runtime,
)
from fire_agent_demo.shared.llm.capabilities import CapabilityProfile
from fire_agent_demo.shared.llm.contracts import (
    ChatModelAPIStatusError,
    ChatModelConnectionError,
    ChatModelError,
    ChatModelResponse,
    ChatModelResponseError,
    ChatModelTimeoutError,
    redact_sensitive_text,
)
from fire_agent_demo.shared.offline_guard import (
    assert_offline_transport_allowed,
    offline_method_reproduction_enabled,
)


RUNTIME_LLM_CALLER = "agent_brain"


def _assert_runtime_llm_caller(*, caller: str, enforced: bool) -> None:
    """Keep the transport caller boundary fail-closed for runtime clients."""

    if enforced and caller != RUNTIME_LLM_CALLER:
        raise PermissionError(
            f"LLM caller {caller!r} is forbidden; allowed caller: {RUNTIME_LLM_CALLER}"
        )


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
        http_client: httpx.Client | None = None,
        async_http_client: httpx.AsyncClient | None = None,
        capability_profile: CapabilityProfile | dict[str, Any] | None = None,
    ) -> None:
        if offline_method_reproduction_enabled():
            assert_offline_transport_allowed("OpenAI-compatible LLM transport")
        if enforce_runtime_boundary and network_llm_disabled_by_runtime():
            raise RuntimeError(
                "Network LLM client is disabled by the engineering E2E runtime guard"
            )
        self.config = config
        if isinstance(capability_profile, dict):
            capability_profile = CapabilityProfile.from_mapping(capability_profile)
        if capability_profile is None and config.capability_profile_id:
            token_parameter = config.token_limit_parameter
            if token_parameter == "auto":
                token_parameter = "max_tokens"
            if (
                token_parameter == "max_output_tokens"
                and config.request_protocol != "responses"
            ):
                token_parameter = "max_tokens"
            capability_profile = CapabilityProfile(
                profile_id=config.capability_profile_id,
                model_requested=config.model,
                variant_requested=config.reasoning_effort or "",
                protocol=config.request_protocol,
                parameter_binding=config.reasoning_effort_binding or "none",
                token_limit_parameter=token_parameter,
                supports_store=bool(config.supports_store),
                temperature_supported=(
                    True
                    if config.temperature_supported is None
                    else config.temperature_supported
                ),
            )
        self.capability_profile = capability_profile
        self.enforce_runtime_boundary = enforce_runtime_boundary
        timeout = httpx.Timeout(
            connect=config.connect_timeout,
            read=config.read_timeout,
            write=config.write_timeout,
            pool=config.connect_timeout,
        )
        client_args: dict[str, Any] = {
            "api_key": config.api_key_value(),
            "base_url": config.base_url,
            "timeout": timeout,
            "max_retries": config.max_retries,
        }
        if config.extra_headers:
            client_args["default_headers"] = dict(config.extra_headers)
        if http_client is not None:
            client_args["http_client"] = http_client
        # Preserve an explicitly injected client for the SDK-header 403
        # compatibility retry.  Replacing it with a fresh client would escape
        # MockTransport/offline isolation and could emit an unintended request.
        self._http_client = http_client
        self.client = sync_client or OpenAI(**client_args)
        async_args = dict(client_args)
        async_args.pop("http_client", None)
        if async_http_client is not None:
            async_args["http_client"] = async_http_client
        self.async_client = async_client or AsyncOpenAI(**async_args)

    def _request_args(
        self,
        messages: list[dict[str, str]],
        *,
        stream: bool,
    ) -> dict[str, Any]:
        arguments: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "stream": stream,
        }
        profile = self.capability_profile
        if profile is None or profile.temperature_supported:
            arguments["temperature"] = self.config.temperature
        token_parameter = self.config.token_limit_parameter
        if token_parameter == "auto":
            token_parameter = "max_tokens"
        if profile is not None:
            token_parameter = profile.token_limit_parameter
        arguments[token_parameter] = self._token_value(token_parameter)
        if self.config.store and (profile is None or profile.supports_store):
            arguments["store"] = True
        elif (
            self.config.store is False
            and profile is not None
            and profile.supports_store
        ):
            arguments["store"] = False
        if self.config.reasoning_effort and profile is not None:
            if profile.parameter_binding == "top_level":
                arguments["reasoning_effort"] = self.config.reasoning_effort
            elif profile.parameter_binding == "extra_body":
                body = dict(self.config.extra_body)
                body["reasoning_effort"] = self.config.reasoning_effort
                arguments["extra_body"] = body
        elif self.config.extra_body:
            arguments["extra_body"] = dict(self.config.extra_body)
        return arguments

    def _token_value(self, token_parameter: str) -> int:
        if token_parameter in {"max_completion_tokens", "max_output_tokens"}:
            return self.config.max_completion_tokens or self.config.max_tokens
        return self.config.max_tokens

    def _response_metadata(
        self,
        *,
        response_model: str | None,
        usage: dict[str, Any] | None,
        request_id: str | None,
        started: float,
    ) -> dict[str, Any]:
        profile = self.capability_profile
        return {
            "finish_reason": None,
            "configured_model": self.config.model,
            "response_model": response_model,
            "model_identity_match": bool(
                response_model and response_model == self.config.model
            ),
            "provider_claimed_model_id": response_model,
            "provider_identity_verified": False,
            "reasoning_effort_requested": self.config.reasoning_effort,
            "reasoning_effort_binding": profile.parameter_binding if profile else None,
            "store_requested_false": self.config.store is False,
            "token_limit_parameter": (
                profile.token_limit_parameter
                if profile
                else self.config.token_limit_parameter
            ),
            "usage": usage,
            "latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
            "request_id": request_id,
        }

    def _response(
        self,
        *,
        content: str,
        usage: dict[str, Any] | None,
        stream: bool,
        request_id: str | None,
        response_model: str | None,
        finish_reason: str | None,
        started: float,
    ) -> ChatModelResponse:
        metadata = self._response_metadata(
            response_model=response_model,
            usage=usage,
            request_id=request_id,
            started=started,
        )
        metadata["finish_reason"] = finish_reason
        return ChatModelResponse(
            status="ok",
            adapter=self.config.adapter,
            provider_id=self.config.provider_id,
            model=response_model or self.config.model,
            content=content,
            usage=usage,
            stream=stream,
            request_id=request_id,
            raw_metadata=metadata,
        )

    def _raw_chat_completion(
        self,
        messages: list[dict[str, str]],
        *,
        started: float,
    ) -> ChatModelResponse:
        """Retry a 403 SDK-header rejection with the identical JSON protocol."""
        url = str(self.config.base_url or "").rstrip("/") + "/chat/completions"
        if not url.startswith(("http://", "https://")):
            raise ChatModelConnectionError("OpenAI-compatible base URL is invalid")
        body = self._request_args(messages, stream=False)
        extra = body.pop("extra_body", None)
        if isinstance(extra, dict):
            body.update(extra)
        headers = {
            "Authorization": f"Bearer {self.config.api_key_value()}",
            "Content-Type": "application/json",
        }
        response: httpx.Response | None = None
        timeout = httpx.Timeout(
            connect=self.config.connect_timeout,
            read=self.config.read_timeout,
            write=self.config.write_timeout,
            pool=self.config.connect_timeout,
        )
        for attempt in range(self.config.max_retries + 1):
            try:
                if self._http_client is not None:
                    response = self._http_client.post(url, headers=headers, json=body)
                else:
                    with httpx.Client(timeout=timeout) as client:
                        response = client.post(url, headers=headers, json=body)
                if response.status_code == 429 or response.status_code >= 500:
                    response.raise_for_status()
                break
            except (httpx.TimeoutException, httpx.HTTPStatusError) as exc:
                if attempt >= self.config.max_retries:
                    status = response.status_code if response is not None else None
                    if status is not None:
                        raise ChatModelAPIStatusError(
                            f"OpenAI-compatible endpoint returned HTTP {status}",
                            status_code=status,
                        ) from exc
                    raise ChatModelTimeoutError(
                        "OpenAI-compatible raw request timed out"
                    ) from exc
                time.sleep(float(2**attempt))
        if response is None:
            raise ChatModelConnectionError("OpenAI-compatible raw request failed")
        if response.status_code >= 400:
            raise ChatModelAPIStatusError(
                f"OpenAI-compatible endpoint returned HTTP {response.status_code}",
                status_code=response.status_code,
            )
        try:
            payload = response.json()
            choice = (payload.get("choices") or [])[0]
            content = (choice.get("message") or {}).get("content")
        except (ValueError, IndexError, AttributeError, TypeError) as exc:
            raise ChatModelResponseError(
                "OpenAI-compatible raw response is malformed"
            ) from exc
        if not isinstance(content, str):
            raise ChatModelResponseError(
                "OpenAI-compatible raw response content must be text"
            )
        usage = _usage_dict(payload.get("usage"))
        request_id = response.headers.get("x-request-id") or response.headers.get("request-id")
        return self._response(
            content=content,
            usage=usage,
            stream=False,
            request_id=request_id,
            response_model=str(payload.get("model") or "") or None,
            finish_reason=choice.get("finish_reason"),
            started=started,
        )

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        caller: str,
    ) -> ChatModelResponse:
        _assert_runtime_llm_caller(
            caller=caller, enforced=self.enforce_runtime_boundary
        )
        started = time.perf_counter()
        try:
            if self.config.request_protocol == "responses":
                return self._chat_responses(
                    messages, stream=self.config.stream, started=started
                )
            if self.config.stream:
                return self._consume_stream(
                    self.client.chat.completions.create(
                        **self._request_args(messages, stream=True)
                    ),
                    started=started,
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
                started=started,
            )
        except Exception as exc:
            normalized = _normalized_error(
                exc,
                api_key=self.config.api_key_value(),
            )
            if (
                isinstance(normalized, ChatModelAPIStatusError)
                and normalized.status_code == 403
                and self.config.request_protocol == "chat_completions"
                and not self.config.stream
            ):
                return self._raw_chat_completion(messages, started=started)
            if normalized is exc:
                raise
            raise normalized from exc

    def _consume_stream(
        self, events: Iterable[Any], *, started: float
    ) -> ChatModelResponse:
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
            started=started,
        )

    async def achat(
        self,
        messages: list[dict[str, str]],
        *,
        caller: str,
    ) -> ChatModelResponse:
        _assert_runtime_llm_caller(
            caller=caller, enforced=self.enforce_runtime_boundary
        )
        started = time.perf_counter()
        try:
            if self.config.request_protocol == "responses":
                return await self._achat_responses(
                    messages, stream=self.config.stream, started=started
                )
            if self.config.stream:
                stream = await self.async_client.chat.completions.create(
                    **self._request_args(messages, stream=True)
                )
                return await self._consume_async_stream(stream, started=started)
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
                started=started,
            )
        except Exception as exc:
            normalized = _normalized_error(
                exc,
                api_key=self.config.api_key_value(),
            )
            if normalized is exc:
                raise
            raise normalized from exc

    def _chat_responses(
        self,
        messages: list[dict[str, str]],
        *,
        stream: bool,
        started: float,
    ) -> ChatModelResponse:
        if not hasattr(self.client, "responses"):
            raise ChatModelResponseError(
                "Responses protocol is not available on client"
            )
        if stream:
            raise ChatModelResponseError(
                "Responses streaming is not enabled by the frozen capability profile"
            )
        arguments: dict[str, Any] = {
            "model": self.config.model,
            "input": messages,
            "stream": False,
        }
        profile = self.capability_profile
        token_parameter = (
            profile.token_limit_parameter
            if profile
            else self.config.token_limit_parameter
        )
        if token_parameter == "auto":
            token_parameter = "max_tokens"
        arguments["max_output_tokens"] = self._token_value(token_parameter)
        if profile is None or profile.temperature_supported:
            arguments["temperature"] = self.config.temperature
        if self.config.store and (profile is None or profile.supports_store):
            arguments["store"] = True
        elif (
            self.config.store is False
            and profile is not None
            and profile.supports_store
        ):
            arguments["store"] = False
        if (
            self.config.reasoning_effort
            and profile
            and profile.parameter_binding == "responses_reasoning"
        ):
            arguments["reasoning"] = {"effort": self.config.reasoning_effort}
        response = self.client.responses.create(**arguments)
        content = getattr(response, "output_text", None)
        if not isinstance(content, str):
            raise ChatModelResponseError("Responses response is missing output_text")
        return ChatModelResponse(
            status="ok",
            adapter=self.config.adapter,
            provider_id=self.config.provider_id,
            model=getattr(response, "model", None) or self.config.model,
            content=content,
            usage=_usage_dict(getattr(response, "usage", None)),
            stream=stream,
            request_id=_request_id(response),
            raw_metadata={
                "configured_model": self.config.model,
                "response_model": getattr(response, "model", None),
                "model_identity_match": getattr(response, "model", None)
                == self.config.model,
                "provider_claimed_model_id": getattr(response, "model", None),
                "provider_identity_verified": False,
                "reasoning_effort_requested": self.config.reasoning_effort,
                "reasoning_effort_binding": profile.parameter_binding
                if profile
                else None,
                "store_requested_false": self.config.store is False,
                "token_limit_parameter": "max_output_tokens",
                "usage": _usage_dict(getattr(response, "usage", None)),
                "latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
                "request_id": _request_id(response),
            },
        )

    async def _achat_responses(
        self,
        messages: list[dict[str, str]],
        *,
        stream: bool,
        started: float,
    ) -> ChatModelResponse:
        if not hasattr(self.async_client, "responses"):
            raise ChatModelResponseError(
                "Responses protocol is not available on client"
            )
        if stream:
            raise ChatModelResponseError(
                "Responses streaming is not enabled by the frozen capability profile"
            )
        arguments: dict[str, Any] = {
            "model": self.config.model,
            "input": messages,
            "stream": False,
        }
        profile = self.capability_profile
        token_parameter = (
            profile.token_limit_parameter
            if profile
            else self.config.token_limit_parameter
        )
        if token_parameter == "auto":
            token_parameter = "max_tokens"
        arguments["max_output_tokens"] = self._token_value(token_parameter)
        if profile is None or profile.temperature_supported:
            arguments["temperature"] = self.config.temperature
        if self.config.store and (profile is None or profile.supports_store):
            arguments["store"] = True
        elif (
            self.config.store is False
            and profile is not None
            and profile.supports_store
        ):
            arguments["store"] = False
        if (
            self.config.reasoning_effort
            and profile
            and profile.parameter_binding == "responses_reasoning"
        ):
            arguments["reasoning"] = {"effort": self.config.reasoning_effort}
        response = await self.async_client.responses.create(**arguments)
        content = getattr(response, "output_text", None)
        if not isinstance(content, str):
            raise ChatModelResponseError("Responses response is missing output_text")
        return ChatModelResponse(
            status="ok",
            adapter=self.config.adapter,
            provider_id=self.config.provider_id,
            model=getattr(response, "model", None) or self.config.model,
            content=content,
            usage=_usage_dict(getattr(response, "usage", None)),
            stream=stream,
            request_id=_request_id(response),
            raw_metadata={
                "configured_model": self.config.model,
                "response_model": getattr(response, "model", None),
                "model_identity_match": getattr(response, "model", None)
                == self.config.model,
                "provider_claimed_model_id": getattr(response, "model", None),
                "provider_identity_verified": False,
                "reasoning_effort_requested": self.config.reasoning_effort,
                "reasoning_effort_binding": profile.parameter_binding
                if profile
                else None,
                "store_requested_false": self.config.store is False,
                "token_limit_parameter": "max_output_tokens",
                "usage": _usage_dict(getattr(response, "usage", None)),
                "latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
                "request_id": _request_id(response),
            },
        )

    async def _consume_async_stream(
        self,
        events: AsyncIterator[Any],
        *,
        started: float,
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
            started=started,
        )


class MockChatModelClient:
    """Offline generic mock used for factory and transport contract tests."""

    def __init__(
        self, config: ChatModelConfig, *, enforce_runtime_boundary: bool = True
    ) -> None:
        self.config = config
        self.enforce_runtime_boundary = enforce_runtime_boundary

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        caller: str,
    ) -> ChatModelResponse:
        assert_offline_transport_allowed("LLM transport (including mock)")
        del messages
        _assert_runtime_llm_caller(
            caller=caller, enforced=self.enforce_runtime_boundary
        )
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
    "RUNTIME_LLM_CALLER",
    "SiliconFlowLLMClient",
    "load_llm_config_from_env",
]
