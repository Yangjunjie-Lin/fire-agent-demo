from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from fire_agent_demo.shared.llm.config import (
    ChatModelConfig,
    SecretValue,
    load_chat_model_config,
    safe_config_json,
)
from fire_agent_demo.shared.llm.factory import create_chat_model_client


def _generic_env(**overrides: str) -> dict[str, str]:
    values = {
        "LLM_ADAPTER": "openai_compatible",
        "LLM_PROVIDER_ID": "custom-fixture",
        "LLM_API_KEY": "fixture-key-never-sent",
        "LLM_BASE_URL": "https://example.invalid/v1",
        "LLM_MODEL": "provider/model-fixture",
        "LLM_TEMPERATURE": "0.2",
        "LLM_MAX_TOKENS": "1200",
        "LLM_CONNECT_TIMEOUT_SECONDS": "10",
        "LLM_READ_TIMEOUT_SECONDS": "120",
        "LLM_WRITE_TIMEOUT_SECONDS": "20",
        "LLM_MAX_RETRIES": "2",
        "LLM_STREAM": "0",
    }
    values.update(overrides)
    return values


def test_generic_llm_environment_loads_without_provider_defaults() -> None:
    config = load_chat_model_config(environment=_generic_env())
    assert config is not None
    assert config.adapter == "openai_compatible"
    assert config.provider_id == "custom-fixture"
    assert config.model == "provider/model-fixture"
    assert config.base_url == "https://example.invalid/v1"
    assert config.max_retries == 2
    assert config.configuration_source == "generic_env"
    assert "siliconflow" not in repr(config).lower()


def test_generic_variables_take_priority_over_deprecated_variables() -> None:
    env = _generic_env(
        SILICONFLOW_API_KEY="legacy-key",
        SILICONFLOW_BASE_URL="https://legacy.invalid/v1",
        SILICONFLOW_MODEL="legacy-model",
    )
    config = load_chat_model_config(environment=env)
    assert config is not None
    assert config.provider_id == "custom-fixture"
    assert config.model == "provider/model-fixture"
    assert config.base_url == "https://example.invalid/v1"
    assert config.configuration_source == "generic_env"


def test_deprecated_variables_are_a_secret_safe_fallback() -> None:
    env = {
        "SILICONFLOW_API_KEY": "legacy-key-never-sent",
        "SILICONFLOW_BASE_URL": "https://legacy.invalid/v1",
        "SILICONFLOW_MODEL": "legacy-model",
    }
    with pytest.warns(FutureWarning, match="deprecated"):
        config = load_chat_model_config(environment=env)
    assert config is not None
    assert config.provider_id == "siliconflow"
    assert config.configuration_source == "deprecated_siliconflow_env"
    assert "legacy-key-never-sent" not in repr(config)
    assert "legacy-key-never-sent" not in safe_config_json(config)


def test_missing_key_is_unconfigured_and_missing_model_fails_closed() -> None:
    assert load_chat_model_config(environment={"LLM_MODEL": "fixture-model"}) is None
    with pytest.raises(ValueError, match="model"):
        load_chat_model_config(
            environment={"LLM_API_KEY": "fixture-key-never-sent"}
        )


def test_no_siliconflow_endpoint_or_model_is_implicitly_selected() -> None:
    with pytest.raises(ValueError, match="model"):
        load_chat_model_config(
            environment={
                "LLM_API_KEY": "fixture-key-never-sent",
                "LLM_PROVIDER_ID": "custom",
            }
        )


def test_non_ascii_placeholder_key_is_rejected_without_echoing_secret() -> None:
    secret = "你的key"
    with pytest.raises(ValueError) as captured:
        load_chat_model_config(
            environment={
                "LLM_API_KEY": secret,
                "LLM_MODEL": "fixture-model",
            }
        )
    assert secret not in str(captured.value)
    assert "non-ASCII" in str(captured.value)


def test_runtime_config_precedes_generic_tuning_and_model() -> None:
    runtime = SimpleNamespace(
        agent_brain=SimpleNamespace(
            adapter="openai_compatible",
            provider_id="runtime-provider",
            base_url="https://runtime.invalid/v1",
            model="runtime-model",
            temperature=0.0,
            max_tokens=333,
            timeout_seconds=45,
            max_retries=1,
            stream=False,
        )
    )
    config = load_chat_model_config(
        runtime_config=runtime,
        environment=_generic_env(),
    )
    assert config is not None
    assert config.provider_id == "runtime-provider"
    assert config.model == "runtime-model"
    assert config.temperature == 0
    assert config.max_tokens == 333
    assert config.read_timeout == 45
    assert config.configuration_source == "runtime_config"


def test_runtime_network_guard_prevents_resolution_and_client_creation() -> None:
    env = _generic_env(FIRE_AGENT_E2E_NETWORK_LLM_DISABLED="1")
    assert load_chat_model_config(environment=env) is None
    config = ChatModelConfig(
        adapter="openai_compatible",
        provider_id="custom",
        api_key="fixture-key-never-sent",
        model="fixture-model",
    )
    with pytest.MonkeyPatch.context() as monkeypatch:
        monkeypatch.setenv("FIRE_AGENT_E2E_NETWORK_LLM_DISABLED", "1")
        with pytest.raises(RuntimeError, match="runtime guard"):
            create_chat_model_client(config)


def test_safe_serialization_never_contains_key_or_raw_endpoint() -> None:
    key = "fixture-key-never-sent"
    config = ChatModelConfig(
        adapter="openai_compatible",
        provider_id="custom",
        api_key=key,
        base_url="https://example.invalid/v1?token=must-not-serialize",
        model="fixture-model",
    )
    serialized = safe_config_json(config)
    payload = json.loads(serialized)
    assert key not in serialized
    assert "must-not-serialize" not in serialized
    assert "api_key" not in payload
    assert "base_url" not in payload


def test_extra_body_is_recursively_secret_safe_without_mutating_source() -> None:
    class UnsafeObject:
        def __repr__(self) -> str:
            return "UnsafeObject(secret-value)"

    extra_body = {
        "enable_thinking": True,
        "thinking_budget": 1000,
        "response_format": {"type": "json_object"},
        "seed": 7,
        "nested": {
            "api_key": "secret-value",
            "token": "secret-token",
            "endpoint": "https://host.invalid/v1?token=secret",
            "authorization_text": "Authorization: Bearer bearer-secret",
            "wrapped": SecretValue("wrapped-secret"),
            "opaque": UnsafeObject(),
        },
    }
    config = ChatModelConfig(
        adapter="openai_compatible",
        provider_id="custom",
        api_key="transport-secret",
        model="fixture-model",
        extra_body=extra_body,
    )

    safe = config.to_safe_dict()
    serialized = json.dumps(safe, sort_keys=True)

    assert safe["extra_body"]["enable_thinking"] is True
    assert safe["extra_body"]["thinking_budget"] == 1000
    assert safe["extra_body"]["response_format"] == {"type": "json_object"}
    assert safe["extra_body"]["seed"] == 7
    assert "secret-value" not in serialized
    assert "secret-token" not in serialized
    assert "bearer-secret" not in serialized
    assert "wrapped-secret" not in serialized
    assert "?token=" not in serialized
    assert "UnsafeObject(secret-value)" not in serialized
    assert extra_body["nested"]["api_key"] == "secret-value"
    assert extra_body["nested"]["endpoint"].endswith("?token=secret")
    assert "transport-secret" not in repr(config)
    assert "secret-value" not in safe_config_json(config)
