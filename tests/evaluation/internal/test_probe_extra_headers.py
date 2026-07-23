from __future__ import annotations

import pytest
import yaml

from scripts.evaluation.internal.capabilities.probe_agent_endpoint import (
    probe_agent_endpoint,
)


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
