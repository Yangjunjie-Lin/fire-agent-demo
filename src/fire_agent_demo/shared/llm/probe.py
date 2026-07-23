"""SDK-path capability probe helpers for OpenAI-compatible Agent Brain models."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Mapping

import httpx
import openai

from fire_agent_demo.shared.llm.capabilities import CapabilityProfile
from fire_agent_demo.shared.llm.client import OpenAICompatibleChatClient
from fire_agent_demo.shared.llm.config import ChatModelConfig, OPENAI_COMPATIBLE_ADAPTER
from fire_agent_demo.shared.llm.contracts import (
    ChatModelAPIStatusError,
    ChatModelConnectionError,
    ChatModelError,
    ChatModelResponseError,
    ChatModelTimeoutError,
)

PROBE_PROMPT = 'Return only this JSON object: {"probe":"ok"}'

PROTOCOLS = ("chat_completions", "responses")
REASONING_BINDINGS = ("top_level", "extra_body", "responses_reasoning", "none")
TEMPERATURE_MODES = ("temperature=0", "omit")
STORE_MODES = ("store=false", "omit")
FORBIDDEN_CREDENTIAL_HEADERS = frozenset({
    "authorization",
    "x-api-key",
    "api-key",
    "proxy-authorization",
})


def validate_provider_extra_headers(value: Mapping[str, Any] | None) -> dict[str, str]:
    """Normalize public provider headers and reject credential-bearing names."""
    headers = {str(name): str(item) for name, item in dict(value or {}).items()}
    if any(name.casefold() in FORBIDDEN_CREDENTIAL_HEADERS for name in headers):
        raise ValueError("provider extra_headers must not contain credentials")
    return headers


def openai_sdk_version() -> str:
    """Return the installed OpenAI Python SDK version without exposing credentials."""

    return str(getattr(openai, "__version__", "unknown"))


@dataclass(slots=True)
class ProbeAttemptResult:
    model_requested: str
    variant_requested: str
    protocol: str
    reasoning_binding: str
    token_limit_parameter: str
    temperature_mode: str
    store_mode: str
    sdk_version: str
    sdk_call_constructed: bool
    sdk_parameter_accepted: bool
    http_request_sent: bool
    http_status: int | None
    endpoint_response_accepted: bool
    response_schema_valid: bool
    supported: bool
    response_model: str | None
    provider_claimed_model_id: str | None
    provider_identity_verified: bool
    model_identity_match: bool
    usage_available: bool
    request_id_present: bool
    finish_reason: str | None
    latency_ms: float | None
    error_stage: str | None
    error_type: str | None
    error_message_redacted: str | None
    usage: dict[str, Any] | None
    capability_profile_id: str | None

    def to_public_dict(self) -> dict[str, Any]:
        temperature_supported = self.temperature_mode != "omit"
        supports_store = self.store_mode == "store=false"
        return {
            "model_requested": self.model_requested,
            "variant_requested": self.variant_requested,
            "protocol": self.protocol,
            "reasoning_binding": self.reasoning_binding,
            "parameter_binding": self.reasoning_binding,
            "token_limit_parameter": self.token_limit_parameter,
            "temperature_mode": self.temperature_mode,
            "store_mode": self.store_mode,
            "temperature_supported": temperature_supported,
            "supports_store": supports_store,
            "store_requested_false": supports_store,
            "sdk_version": self.sdk_version,
            "sdk_call_constructed": self.sdk_call_constructed,
            "sdk_parameter_accepted": self.sdk_parameter_accepted,
            "http_request_sent": self.http_request_sent,
            "http_status": self.http_status,
            "endpoint_response_accepted": self.endpoint_response_accepted,
            "response_schema_valid": self.response_schema_valid,
            "supported": self.supported,
            "response_model": self.response_model,
            "provider_claimed_model_id": self.provider_claimed_model_id,
            "provider_identity_verified": False,
            "model_identity_match": self.model_identity_match,
            "usage_available": self.usage_available,
            "request_id_present": self.request_id_present,
            "finish_reason": self.finish_reason,
            "latency_ms": self.latency_ms,
            "error_stage": self.error_stage,
            "error_type": self.error_type,
            "error_message_redacted": self.error_message_redacted,
            "capability_profile_id": self.capability_profile_id,
        }


def binding_compatible(protocol: str, reasoning_binding: str) -> bool:
    if protocol == "chat_completions":
        return reasoning_binding in {"top_level", "extra_body", "none"}
    if protocol == "responses":
        return reasoning_binding in {"responses_reasoning", "none"}
    return False


def token_parameters_for_protocol(protocol: str) -> tuple[str, ...]:
    if protocol == "responses":
        return ("max_output_tokens",)
    return ("max_completion_tokens", "max_tokens")


def iter_probe_matrix() -> list[tuple[str, str, str, str, str]]:
    """Fixed-order minimal search space: protocol → binding → token → temp → store."""

    matrix: list[tuple[str, str, str, str, str]] = []
    for protocol in PROTOCOLS:
        for binding in REASONING_BINDINGS:
            if not binding_compatible(protocol, binding):
                continue
            for token_parameter in token_parameters_for_protocol(protocol):
                for temperature_mode in TEMPERATURE_MODES:
                    for store_mode in STORE_MODES:
                        matrix.append(
                            (
                                protocol,
                                binding,
                                token_parameter,
                                temperature_mode,
                                store_mode,
                            )
                        )
    return matrix


def _public_error(error_type: str, *, status_code: int | None = None) -> str:
    if status_code is not None:
        return f"{error_type}: HTTP {status_code}"
    return error_type


def _is_sdk_parameter_rejection(exc: BaseException) -> bool:
    """Return whether the failure happened before any HTTP request left the SDK."""

    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, TypeError):
            return True
        message = str(current).lower()
        if "unexpected keyword argument" in message:
            return True
        current = current.__cause__ or current.__context__
    return False


def _validate_probe_content(content: str) -> bool:
    try:
        parsed = json.loads(content)
    except (TypeError, ValueError, json.JSONDecodeError):
        return False
    return isinstance(parsed, dict) and parsed.get("probe") == "ok"


def build_probe_client(
    *,
    model: str,
    variant: str,
    protocol: str,
    reasoning_binding: str,
    token_limit_parameter: str,
    temperature_mode: str,
    store_mode: str,
    base_url: str,
    api_key: str,
    provider_id: str,
    extra_headers: Mapping[str, str] | None = None,
    max_tokens: int = 64,
    sync_client: Any = None,
    http_client: httpx.Client | None = None,
) -> tuple[OpenAICompatibleChatClient, CapabilityProfile, ChatModelConfig]:
    temperature_supported = temperature_mode != "omit"
    supports_store = store_mode == "store=false"
    profile_id = (
        f"{model}:{variant}:{protocol}:{reasoning_binding}:"
        f"{token_limit_parameter}:{temperature_mode}:{store_mode}"
    )
    profile = CapabilityProfile(
        profile_id=profile_id,
        model_requested=model,
        variant_requested=variant,
        protocol=protocol,
        parameter_binding=reasoning_binding,
        token_limit_parameter=token_limit_parameter,
        supports_store=supports_store,
        temperature_supported=temperature_supported,
    )
    config_token_parameter = (
        "max_completion_tokens"
        if token_limit_parameter in {"max_completion_tokens", "max_output_tokens"}
        else "max_tokens"
    )
    config = ChatModelConfig(
        adapter=OPENAI_COMPATIBLE_ADAPTER,
        provider_id=provider_id,
        extra_headers=dict(extra_headers or {}),
        api_key=api_key,
        base_url=base_url,
        model=model,
        temperature=0.0,
        max_tokens=max_tokens,
        max_completion_tokens=max_tokens,
        token_limit_parameter=config_token_parameter,
        request_protocol=protocol,
        reasoning_effort=None if reasoning_binding == "none" else variant,
        reasoning_effort_binding=reasoning_binding,
        store=False,
        supports_store=supports_store,
        temperature_supported=temperature_supported,
        capability_profile_id=profile_id,
        max_retries=0,
        connect_timeout=15.0,
        read_timeout=180.0,
        write_timeout=30.0,
    )
    client = OpenAICompatibleChatClient(
        config,
        enforce_runtime_boundary=False,
        sync_client=sync_client,
        http_client=http_client,
        capability_profile=profile,
    )
    return client, profile, config


def attempt_sdk_capability_probe(
    *,
    model: str,
    variant: str,
    protocol: str,
    reasoning_binding: str,
    token_limit_parameter: str,
    temperature_mode: str,
    store_mode: str,
    base_url: str,
    api_key: str,
    provider_id: str,
    extra_headers: Mapping[str, str] | None = None,
    max_tokens: int = 64,
    sync_client: Any = None,
    http_client: httpx.Client | None = None,
) -> ProbeAttemptResult:
    """Probe one capability combination through the production SDK client path."""

    sdk_version = str(getattr(openai, "__version__", "unknown"))
    base = ProbeAttemptResult(
        model_requested=model,
        variant_requested=variant,
        protocol=protocol,
        reasoning_binding=reasoning_binding,
        token_limit_parameter=token_limit_parameter,
        temperature_mode=temperature_mode,
        store_mode=store_mode,
        sdk_version=sdk_version,
        sdk_call_constructed=False,
        sdk_parameter_accepted=False,
        http_request_sent=False,
        http_status=None,
        endpoint_response_accepted=False,
        response_schema_valid=False,
        supported=False,
        response_model=None,
        provider_claimed_model_id=None,
        provider_identity_verified=False,
        model_identity_match=False,
        usage_available=False,
        request_id_present=False,
        finish_reason=None,
        latency_ms=None,
        error_stage=None,
        error_type=None,
        error_message_redacted=None,
        usage=None,
        capability_profile_id=None,
    )
    started = time.perf_counter()
    try:
        client, profile, _config = build_probe_client(
            model=model,
            variant=variant,
            protocol=protocol,
            reasoning_binding=reasoning_binding,
            token_limit_parameter=token_limit_parameter,
            temperature_mode=temperature_mode,
            store_mode=store_mode,
            base_url=base_url,
            api_key=api_key,
            provider_id=provider_id,
            extra_headers=extra_headers,
            max_tokens=max_tokens,
            sync_client=sync_client,
            http_client=http_client,
        )
    except (TypeError, ValueError) as exc:
        base.error_stage = "sdk_construct"
        base.error_type = "sdk_construct_error"
        base.error_message_redacted = exc.__class__.__name__
        base.latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return base

    base.sdk_call_constructed = True
    base.capability_profile_id = profile.profile_id
    messages = [{"role": "user", "content": PROBE_PROMPT}]
    try:
        response = client.chat(messages, caller="agent_capability_probe")
    except TypeError:
        base.error_stage = "sdk_parameter"
        base.error_type = "sdk_parameter_rejected"
        base.error_message_redacted = "sdk_parameter_not_accepted"
        base.latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        return base
    except ChatModelError as exc:
        base.latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        if _is_sdk_parameter_rejection(exc):
            base.error_stage = "sdk_parameter"
            base.error_type = "sdk_parameter_rejected"
            base.error_message_redacted = "sdk_parameter_not_accepted"
            return base
        base.sdk_parameter_accepted = True
        base.http_request_sent = True
        if isinstance(exc, ChatModelTimeoutError):
            base.error_stage = "transport"
            base.error_type = "timeout"
            base.error_message_redacted = "request_timed_out"
            return base
        if isinstance(exc, ChatModelConnectionError):
            base.error_stage = "transport"
            base.error_type = "connection_failure"
            base.error_message_redacted = "endpoint_connection_failed"
            return base
        if isinstance(exc, ChatModelAPIStatusError):
            status = exc.status_code
            base.http_status = status
            if status in {401, 403}:
                base.error_stage = "authentication"
                base.error_type = "authentication_failure"
            elif status in {400, 422}:
                base.error_stage = "endpoint"
                base.error_type = "unsupported_parameter"
            else:
                base.error_stage = "endpoint"
                base.error_type = "http_error"
            base.error_message_redacted = _public_error(
                base.error_type, status_code=status
            )
            return base
        if isinstance(exc, ChatModelResponseError):
            base.endpoint_response_accepted = True
            base.error_stage = "response"
            base.error_type = "malformed_response"
            base.error_message_redacted = "response_schema_invalid"
            return base
        base.error_stage = "sdk"
        base.error_type = "sdk_error"
        base.error_message_redacted = "sdk_error"
        return base
    except Exception as exc:  # pragma: no cover - defensive boundary
        base.latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
        if isinstance(exc, TypeError):
            base.error_stage = "sdk_parameter"
            base.error_type = "sdk_parameter_rejected"
            base.error_message_redacted = "sdk_parameter_not_accepted"
            return base
        base.sdk_parameter_accepted = True
        base.http_request_sent = True
        base.error_stage = "sdk"
        base.error_type = "sdk_error"
        base.error_message_redacted = exc.__class__.__name__
        return base

    base.sdk_parameter_accepted = True
    base.http_request_sent = True
    base.http_status = 200
    base.endpoint_response_accepted = True
    base.latency_ms = float(response.raw_metadata.get("latency_ms") or round(
        (time.perf_counter() - started) * 1000.0, 3
    ))
    content = response.content
    schema_valid = bool(content) and _validate_probe_content(content)
    base.response_schema_valid = schema_valid
    response_model = (
        str(response.raw_metadata.get("response_model") or response.model or "")
        or None
    )
    base.response_model = response_model
    base.provider_claimed_model_id = response_model
    base.model_identity_match = bool(response_model and response_model == model)
    usage = response.usage if isinstance(response.usage, Mapping) else None
    base.usage = dict(usage) if usage is not None else None
    base.usage_available = usage is not None
    base.request_id_present = bool(response.request_id)
    base.finish_reason = response.raw_metadata.get("finish_reason")
    if not schema_valid:
        base.error_stage = "response"
        base.error_type = "malformed_response"
        base.error_message_redacted = "response_schema_invalid"
        return base
    base.supported = True
    base.capability_profile_id = profile.profile_id
    return base


__all__ = [
    "PROBE_PROMPT",
    "ProbeAttemptResult",
    "attempt_sdk_capability_probe",
    "binding_compatible",
    "build_probe_client",
    "iter_probe_matrix",
    "openai_sdk_version",
    "token_parameters_for_protocol",
    "validate_provider_extra_headers",
]
