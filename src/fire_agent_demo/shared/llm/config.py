"""Generic chat-model configuration and environment resolution."""

from __future__ import annotations

import json
import hashlib
import os
import warnings
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, Mapping

from fire_agent_demo.shared.llm.contracts import sanitize_public_metadata
from fire_agent_demo.shared.paths import REPO_ROOT
from fire_agent_demo.shared.offline_guard import (
    offline_method_reproduction_enabled,
)


try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None


OPENAI_COMPATIBLE_ADAPTER = "openai_compatible"
MOCK_ADAPTER = "mock"
_E2E_RUNTIME_GUARD_ENV = "FIRE_AGENT_E2E_NETWORK_LLM_DISABLED"
_MISSING = object()

if load_dotenv is not None:
    load_dotenv(REPO_ROOT / ".env", override=False)


class SecretValue:
    """Minimal non-serializing secret wrapper used by shared configuration."""

    __slots__ = ("__value",)

    def __init__(self, value: str) -> None:
        self.__value = value

    def get_secret_value(self) -> str:
        return self.__value

    def __repr__(self) -> str:
        return "SecretValue('[REDACTED]')"

    def __str__(self) -> str:
        return "[REDACTED]"

    def __deepcopy__(self, memo: dict[int, Any]) -> "SecretValue":
        del memo
        return self


@dataclass(frozen=True, slots=True)
class ChatModelConfig:
    """Configuration for a provider-neutral chat-model adapter.

    ``api_key`` is deliberately excluded from repr and from ``to_safe_dict``.
    Callers must never serialize the dataclass with a generic serializer.
    """

    adapter: str
    provider_id: str
    api_key: SecretValue | str = field(repr=False)
    model: str
    base_url: str | None = None
    temperature: float = 0.2
    max_tokens: int = 1200
    connect_timeout: float = 10.0
    read_timeout: float = 120.0
    write_timeout: float = 20.0
    max_retries: int = 0
    stream: bool = False
    extra_headers: dict[str, str] = field(default_factory=dict)
    extra_body: dict[str, Any] = field(default_factory=dict)
    reasoning_effort: str | None = None
    store: bool = False
    max_completion_tokens: int | None = None
    token_limit_parameter: str = "auto"
    request_protocol: str = "chat_completions"
    capability_profile_id: str | None = None
    reasoning_effort_binding: str | None = None
    supports_store: bool | None = None
    temperature_supported: bool | None = None
    endpoint_label: str | None = None
    configuration_source: str = "explicit"

    def __post_init__(self) -> None:
        adapter = str(self.adapter or "").strip().lower()
        provider_id = str(self.provider_id or "").strip()
        api_key = (
            self.api_key.get_secret_value()
            if isinstance(self.api_key, SecretValue)
            else str(self.api_key or "").strip()
        )
        model = str(self.model or "").strip()
        base_url = str(self.base_url).strip() if self.base_url else None
        reasoning_effort = _optional_text(self.reasoning_effort)
        token_limit_parameter = str(self.token_limit_parameter or "auto").strip().lower()
        request_protocol = str(self.request_protocol or "chat_completions").strip().lower()
        reasoning_binding = _optional_text(self.reasoning_effort_binding)
        if not adapter:
            raise ValueError("chat model adapter must be explicitly configured")
        if not provider_id:
            raise ValueError("chat model provider_id must be explicitly configured")
        if adapter == OPENAI_COMPATIBLE_ADAPTER and not api_key:
            raise ValueError("missing generic LLM API key")
        if not model:
            raise ValueError("chat model must be explicitly configured")
        _validate_ascii_secret(api_key, label="generic LLM API key")
        if int(self.max_tokens) < 1:
            raise ValueError("chat model max_tokens must be positive")
        if self.max_completion_tokens is not None and int(self.max_completion_tokens) < 1:
            raise ValueError("chat model max_completion_tokens must be positive")
        if token_limit_parameter not in {"auto", "max_tokens", "max_completion_tokens"}:
            raise ValueError("chat model token_limit_parameter must be auto, max_tokens, or max_completion_tokens")
        if request_protocol not in {"chat_completions", "responses"}:
            raise ValueError("chat model request_protocol must be chat_completions or responses")
        if reasoning_binding not in {None, "none", "top_level", "extra_body", "responses_reasoning"}:
            raise ValueError("unsupported chat model reasoning_effort_binding")
        if int(self.max_retries) < 0:
            raise ValueError("chat model max_retries must be non-negative")
        for label, value in (
            ("connect_timeout", self.connect_timeout),
            ("read_timeout", self.read_timeout),
            ("write_timeout", self.write_timeout),
        ):
            if float(value) <= 0:
                raise ValueError(f"chat model {label} must be positive")
        object.__setattr__(self, "adapter", adapter)
        object.__setattr__(self, "provider_id", provider_id)
        object.__setattr__(self, "api_key", SecretValue(api_key))
        object.__setattr__(self, "model", model)
        object.__setattr__(self, "base_url", base_url)
        object.__setattr__(self, "reasoning_effort", reasoning_effort)
        object.__setattr__(self, "store", bool(self.store))
        object.__setattr__(self, "max_completion_tokens", int(self.max_completion_tokens) if self.max_completion_tokens is not None else None)
        object.__setattr__(self, "token_limit_parameter", token_limit_parameter)
        object.__setattr__(self, "request_protocol", request_protocol)
        object.__setattr__(self, "capability_profile_id", _optional_text(self.capability_profile_id))
        object.__setattr__(self, "reasoning_effort_binding", reasoning_binding)
        object.__setattr__(self, "supports_store", self.supports_store if self.supports_store is None else bool(self.supports_store))
        object.__setattr__(self, "temperature_supported", self.temperature_supported if self.temperature_supported is None else bool(self.temperature_supported))
        object.__setattr__(self, "endpoint_label", _optional_text(self.endpoint_label))
        object.__setattr__(self, "temperature", float(self.temperature))
        object.__setattr__(self, "max_tokens", int(self.max_tokens))
        object.__setattr__(self, "connect_timeout", float(self.connect_timeout))
        object.__setattr__(self, "read_timeout", float(self.read_timeout))
        object.__setattr__(self, "write_timeout", float(self.write_timeout))
        object.__setattr__(self, "max_retries", int(self.max_retries))
        object.__setattr__(self, "stream", bool(self.stream))
        object.__setattr__(self, "extra_headers", dict(self.extra_headers))
        object.__setattr__(self, "extra_body", dict(self.extra_body))

    def to_safe_dict(self) -> dict[str, Any]:
        """Return reproducibility metadata without credentials or raw endpoint."""

        return {
            "adapter": self.adapter,
            "provider_id": self.provider_id,
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "max_completion_tokens": self.max_completion_tokens,
            "reasoning_effort": self.reasoning_effort,
            "store": self.store,
            "store_requested_false": self.store is False,
            "token_limit_parameter": self.token_limit_parameter,
            "request_protocol": self.request_protocol,
            "capability_profile_id": self.capability_profile_id,
            "reasoning_effort_binding": self.reasoning_effort_binding,
            "supports_store": self.supports_store,
            "temperature_supported": self.temperature_supported,
            "endpoint_label": self.endpoint_label or self.provider_id,
            "endpoint_sha256": _endpoint_sha256(self.base_url),
            "connect_timeout": self.connect_timeout,
            "read_timeout": self.read_timeout,
            "write_timeout": self.write_timeout,
            "max_retries": self.max_retries,
            "stream": self.stream,
            "extra_body": sanitize_public_metadata(self.extra_body),
            "configuration_source": self.configuration_source,
        }

    def api_key_value(self) -> str:
        """Return the credential only at the transport construction boundary."""

        assert isinstance(self.api_key, SecretValue)
        return self.api_key.get_secret_value()


def _validate_ascii_secret(value: str, *, label: str) -> None:
    try:
        value.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError(
            f"{label} contains non-ASCII characters; replace placeholder text "
            "with a valid credential"
        ) from exc


def _optional_text(value: Any) -> str | None:
    if value is None:
        return None
    normalized = str(value).strip()
    return normalized or None


def _endpoint_sha256(value: str | None) -> str | None:
    if not value:
        return None
    # The digest is safe reproducibility metadata; the raw URL is never emitted.
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _bool_value(value: Any, *, name: str, default: bool = False) -> bool:
    if value is None or str(value).strip() == "":
        return default
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off"}:
        return False
    raise ValueError(f"{name} must be true or false")


def _optional_bool(value: Any, *, name: str) -> bool | None:
    if value is None or str(value).strip() == "":
        return None
    return _bool_value(value, name=name)


def _mapping_value(
    overrides: Mapping[str, Any],
    runtime: Any,
    name: str,
    env: Mapping[str, str],
    env_name: str,
    *,
    legacy_env_name: str | None = None,
    default: Any = None,
) -> tuple[Any, str]:
    value = overrides.get(name, _MISSING)
    if value is not _MISSING and value is not None and str(value).strip() != "":
        return value, "explicit"
    runtime_value = getattr(runtime, name, _MISSING) if runtime is not None else _MISSING
    if (
        runtime_value is not _MISSING
        and runtime_value is not None
        and str(runtime_value).strip() != ""
    ):
        return runtime_value, "runtime_config"
    environment_value = env.get(env_name)
    if environment_value is not None and environment_value.strip() != "":
        return environment_value, "generic_env"
    if legacy_env_name:
        legacy_value = env.get(legacy_env_name)
        if legacy_value is not None and legacy_value.strip() != "":
            return legacy_value, "deprecated_siliconflow_env"
    return default, "default"


def network_llm_disabled_by_runtime(
    environment: Mapping[str, str] | None = None,
) -> bool:
    """Return whether the engineering E2E runtime forbids network LLM use."""

    env = os.environ if environment is None else environment
    return offline_method_reproduction_enabled(env) or _bool_value(
        env.get(_E2E_RUNTIME_GUARD_ENV),
        name=_E2E_RUNTIME_GUARD_ENV,
        default=False,
    )


def load_chat_model_config(
    *,
    runtime_config: Any = None,
    overrides: Mapping[str, Any] | None = None,
    environment: Mapping[str, str] | None = None,
) -> ChatModelConfig | None:
    """Resolve Agent Brain configuration by the documented precedence.

    explicit overrides/runtime config > generic ``LLM_*`` variables >
    deprecated ``SILICONFLOW_*`` variables > unconfigured.
    """

    env = os.environ if environment is None else environment
    if network_llm_disabled_by_runtime(env):
        return None
    values = dict(overrides or {})
    runtime = getattr(runtime_config, "agent_brain", runtime_config)

    api_key, api_source = _mapping_value(
        values,
        None,
        "api_key",
        env,
        "LLM_API_KEY",
        legacy_env_name="SILICONFLOW_API_KEY",
    )
    if not _optional_text(api_key):
        return None

    model, model_source = _mapping_value(
        values,
        runtime,
        "model",
        env,
        "LLM_MODEL",
        legacy_env_name="SILICONFLOW_MODEL",
    )
    if not _optional_text(model):
        raise ValueError("missing generic LLM model configuration")

    base_url, base_url_source = _mapping_value(
        values,
        runtime,
        "base_url",
        env,
        "LLM_BASE_URL",
        legacy_env_name="SILICONFLOW_BASE_URL",
    )
    legacy_used = "deprecated_siliconflow_env" in {
        api_source,
        model_source,
        base_url_source,
    }
    adapter, adapter_source = _mapping_value(
        values,
        runtime,
        "adapter",
        env,
        "LLM_ADAPTER",
        default=OPENAI_COMPATIBLE_ADAPTER,
    )
    provider_id, provider_source = _mapping_value(
        values,
        runtime,
        "provider_id",
        env,
        "LLM_PROVIDER_ID",
        default="siliconflow" if legacy_used else "custom",
    )

    temperature, temperature_source = _mapping_value(
        values,
        runtime,
        "temperature",
        env,
        "LLM_TEMPERATURE",
        default=0.2,
    )
    max_tokens, max_tokens_source = _mapping_value(
        values,
        runtime,
        "max_tokens",
        env,
        "LLM_MAX_TOKENS",
        default=1200,
    )
    connect_timeout, connect_source = _mapping_value(
        values,
        runtime,
        "connect_timeout",
        env,
        "LLM_CONNECT_TIMEOUT_SECONDS",
        default=10,
    )
    runtime_read_timeout = (
        getattr(runtime, "read_timeout", None)
        or getattr(runtime, "timeout_seconds", None)
        if runtime is not None
        else None
    )
    read_timeout, read_source = _mapping_value(
        values,
        (
            SimpleNamespace(read_timeout=runtime_read_timeout)
            if runtime_read_timeout is not None
            else None
        ),
        "read_timeout",
        env,
        "LLM_READ_TIMEOUT_SECONDS",
        default=120,
    )
    write_timeout, write_source = _mapping_value(
        values,
        runtime,
        "write_timeout",
        env,
        "LLM_WRITE_TIMEOUT_SECONDS",
        default=20,
    )
    max_retries, retries_source = _mapping_value(
        values,
        runtime,
        "max_retries",
        env,
        "LLM_MAX_RETRIES",
        default=0,
    )
    stream, stream_source = _mapping_value(
        values,
        runtime,
        "stream",
        env,
        "LLM_STREAM",
        default=False,
    )
    reasoning_effort, reasoning_source = _mapping_value(
        values, runtime, "reasoning_effort", env, "LLM_REASONING_EFFORT", default=None
    )
    store, store_source = _mapping_value(
        values, runtime, "store", env, "LLM_STORE", default=False
    )
    max_completion_tokens, completion_source = _mapping_value(
        values,
        runtime,
        "max_completion_tokens",
        env,
        "LLM_MAX_COMPLETION_TOKENS",
        default=None,
    )
    request_protocol, protocol_source = _mapping_value(
        values, runtime, "request_protocol", env, "LLM_REQUEST_PROTOCOL", default="chat_completions"
    )
    token_limit_parameter, token_parameter_source = _mapping_value(
        values, runtime, "token_limit_parameter", env, "LLM_TOKEN_LIMIT_PARAMETER", default="auto"
    )
    capability_profile_id, profile_source = _mapping_value(
        values, runtime, "capability_profile_id", env, "LLM_CAPABILITY_PROFILE_ID", default=None
    )
    reasoning_effort_binding, binding_source = _mapping_value(
        values, runtime, "reasoning_effort_binding", env, "LLM_REASONING_EFFORT_BINDING", default=None
    )
    supports_store, supports_store_source = _mapping_value(
        values, runtime, "supports_store", env, "LLM_SUPPORTS_STORE", default=None
    )
    temperature_supported, temperature_supported_source = _mapping_value(
        values, runtime, "temperature_supported", env, "LLM_TEMPERATURE_SUPPORTED", default=None
    )

    extra_headers = dict(getattr(runtime, "extra_headers", {}) or {})
    extra_headers.update(dict(values.get("extra_headers") or {}))
    extra_body = dict(values.get("extra_body") or {})
    enable_thinking = _optional_bool(
        env.get("LLM_ENABLE_THINKING"),
        name="LLM_ENABLE_THINKING",
    )
    if enable_thinking is not None and "enable_thinking" not in extra_body:
        extra_body["enable_thinking"] = enable_thinking
    thinking_budget = _optional_text(env.get("LLM_THINKING_BUDGET"))
    if thinking_budget is not None and "thinking_budget" not in extra_body:
        extra_body["thinking_budget"] = int(thinking_budget)

    sources = {
        api_source,
        model_source,
        base_url_source,
        adapter_source,
        provider_source,
        temperature_source,
        max_tokens_source,
        connect_source,
        read_source,
        write_source,
        retries_source,
        stream_source,
        reasoning_source,
        store_source,
        completion_source,
        protocol_source,
        token_parameter_source,
        profile_source,
        binding_source,
        supports_store_source,
        temperature_supported_source,
    }
    if legacy_used:
        configuration_source = "deprecated_siliconflow_env"
        warnings.warn(
            "SILICONFLOW_* Agent Brain variables are deprecated; migrate to "
            "LLM_ADAPTER, LLM_PROVIDER_ID, LLM_API_KEY, LLM_BASE_URL, and LLM_MODEL.",
            FutureWarning,
            stacklevel=2,
        )
    elif "explicit" in sources:
        configuration_source = "explicit"
    elif "runtime_config" in sources:
        configuration_source = "runtime_config"
    else:
        configuration_source = "generic_env"

    return ChatModelConfig(
        adapter=str(adapter),
        provider_id=str(provider_id),
        api_key=str(api_key),
        base_url=_optional_text(base_url),
        model=str(model),
        temperature=float(temperature),
        max_tokens=int(max_tokens),
        connect_timeout=float(connect_timeout),
        read_timeout=float(read_timeout),
        write_timeout=float(write_timeout),
        max_retries=int(max_retries),
        stream=_bool_value(stream, name="LLM_STREAM"),
        extra_headers=extra_headers,
        extra_body=extra_body,
        reasoning_effort=_optional_text(reasoning_effort),
        store=_bool_value(store, name="LLM_STORE", default=False),
        max_completion_tokens=(int(max_completion_tokens) if _optional_text(max_completion_tokens) else None),
        token_limit_parameter=str(token_limit_parameter or "auto"),
        request_protocol=str(request_protocol or "chat_completions"),
        capability_profile_id=_optional_text(capability_profile_id),
        reasoning_effort_binding=_optional_text(reasoning_effort_binding),
        supports_store=(_optional_bool(supports_store, name="LLM_SUPPORTS_STORE") if supports_store is not None else None),
        temperature_supported=(_optional_bool(temperature_supported, name="LLM_TEMPERATURE_SUPPORTED") if temperature_supported is not None else None),
        endpoint_label=_optional_text(values.get("endpoint_label")) or str(provider_id),
        configuration_source=configuration_source,
    )


def load_named_openai_compatible_config(
    endpoint: Mapping[str, Any],
    *,
    environment: Mapping[str, str] | None = None,
    configuration_source: str,
) -> ChatModelConfig:
    """Resolve a non-Agent endpoint using only its explicitly named variables."""

    env = os.environ if environment is None else environment
    api_key_env = str(endpoint.get("api_key_env") or "").strip()
    base_url_env = str(endpoint.get("base_url_env") or "").strip()
    model_env = str(endpoint.get("model_env") or "").strip()
    if not api_key_env:
        raise ValueError("endpoint api_key_env must be explicitly configured")
    api_key = _optional_text(env.get(api_key_env))
    if not api_key:
        raise ValueError(f"missing API key environment variable: {api_key_env}")
    model = _optional_text(endpoint.get("model"))
    if not model and model_env:
        model = _optional_text(env.get(model_env))
    if not model:
        raise ValueError("endpoint model must be explicitly configured")
    timeout = float(endpoint.get("timeout_seconds", 120))
    return ChatModelConfig(
        adapter=str(endpoint.get("adapter") or OPENAI_COMPATIBLE_ADAPTER),
        provider_id=str(endpoint.get("provider_id") or "custom"),
        api_key=api_key,
        base_url=_optional_text(env.get(base_url_env)) if base_url_env else None,
        model=model,
        temperature=float(endpoint.get("temperature", 0)),
        max_tokens=int(endpoint.get("max_tokens", 4096)),
        connect_timeout=float(endpoint.get("connect_timeout_seconds", timeout)),
        read_timeout=float(endpoint.get("read_timeout_seconds", timeout)),
        write_timeout=float(endpoint.get("write_timeout_seconds", timeout)),
        max_retries=int(endpoint.get("max_retries", 0)),
        stream=_bool_value(endpoint.get("stream"), name="endpoint.stream"),
        extra_headers=dict(endpoint.get("extra_headers") or {}),
        extra_body=dict(endpoint.get("extra_body") or {}),
        reasoning_effort=_optional_text(endpoint.get("reasoning_effort")),
        store=_bool_value(endpoint.get("store"), name="endpoint.store", default=False),
        max_completion_tokens=(int(endpoint["max_completion_tokens"]) if endpoint.get("max_completion_tokens") is not None else None),
        token_limit_parameter=str(endpoint.get("token_limit_parameter") or "auto"),
        request_protocol=str(endpoint.get("request_protocol") or "chat_completions"),
        capability_profile_id=_optional_text(endpoint.get("capability_profile_id")),
        reasoning_effort_binding=_optional_text(endpoint.get("reasoning_effort_binding")),
        supports_store=_optional_bool(endpoint.get("supports_store"), name="endpoint.supports_store"),
        temperature_supported=_optional_bool(endpoint.get("temperature_supported"), name="endpoint.temperature_supported"),
        endpoint_label=_optional_text(endpoint.get("endpoint_label")) or str(endpoint.get("provider_id") or "custom"),
        configuration_source=configuration_source,
    )


def safe_config_json(config: ChatModelConfig) -> str:
    """Serialize only redacted, stable model metadata."""

    return json.dumps(config.to_safe_dict(), ensure_ascii=False, sort_keys=True)


__all__ = [
    "ChatModelConfig",
    "MOCK_ADAPTER",
    "OPENAI_COMPATIBLE_ADAPTER",
    "SecretValue",
    "load_chat_model_config",
    "load_named_openai_compatible_config",
    "network_llm_disabled_by_runtime",
    "offline_method_reproduction_enabled",
    "safe_config_json",
    "sanitize_public_metadata",
]
