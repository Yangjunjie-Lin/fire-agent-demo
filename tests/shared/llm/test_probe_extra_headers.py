from __future__ import annotations

import pytest

from fire_agent_demo.shared.llm.probe import (
    build_probe_client,
    validate_provider_extra_headers,
)


def test_probe_client_passes_non_secret_provider_headers() -> None:
    _, _, config = build_probe_client(
        model="gpt-5.6-sol",
        variant="medium",
        protocol="chat_completions",
        reasoning_binding="top_level",
        token_limit_parameter="max_completion_tokens",
        temperature_mode="temperature=0",
        store_mode="store=false",
        base_url="https://example.invalid/v1",
        api_key="test-key",
        provider_id="test-provider",
        extra_headers={"User-Agent": "python-httpx/0.27.2"},
    )

    assert config.extra_headers == {"User-Agent": "python-httpx/0.27.2"}


def test_agent_probe_rejects_credential_headers_in_provider_catalog() -> None:
    with pytest.raises(ValueError, match="must not contain credentials"):
        validate_provider_extra_headers(
            {"Authorization": "must-not-be-accepted"}
        )
