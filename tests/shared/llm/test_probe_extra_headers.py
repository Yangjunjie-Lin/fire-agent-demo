from __future__ import annotations

import pytest
import yaml

from scripts.evaluation.internal.capabilities.probe_agent_endpoint import (
    probe_agent_endpoint,
)
from fire_agent_demo.shared.llm.probe import build_probe_client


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


def test_agent_probe_rejects_credential_headers_in_provider_catalog(tmp_path) -> None:
    catalog = {
        "provider": {
            "provider_id": "test-provider",
            "adapter": "openai_compatible",
            "base_url_env": "LLM_BASE_URL",
            "api_key_env": "LLM_API_KEY",
            "extra_headers": {"Authorization": "must-not-be-accepted"},
        },
        "models": {"test-model": {"variants": ["medium"]}},
    }
    catalog_path = tmp_path / "provider.yaml"
    catalog_path.write_text(yaml.safe_dump(catalog), encoding="utf-8")

    with pytest.raises(ValueError, match="malformed agent probe configuration"):
        probe_agent_endpoint(
            provider_config=catalog_path,
            models=["test-model"],
            variants=["medium"],
            output=tmp_path / "capabilities.json",
            dry_run=True,
            environment={},
        )
