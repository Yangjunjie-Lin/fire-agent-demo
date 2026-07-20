from types import SimpleNamespace

import pytest

from fire_agent_demo.shared.llm.capabilities import CapabilityProfile
from fire_agent_demo.shared.llm.client import OpenAICompatibleChatClient
from fire_agent_demo.shared.llm.config import ChatModelConfig


def test_frozen_profile_selects_max_completion_tokens_and_reasoning_binding() -> None:
    class Completions:
        def __init__(self):
            self.calls = []

        def create(self, **kwargs):
            self.calls.append(kwargs)
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="{}"), finish_reason="stop")],
                usage=None,
                model="served-model",
            )

    completions = Completions()
    config = ChatModelConfig(
        adapter="openai_compatible", provider_id="fixture", api_key="fixture-secret", model="fixture-model",
        reasoning_effort="high", max_completion_tokens=64,
    )
    client = OpenAICompatibleChatClient(
        config,
        enforce_runtime_boundary=False,
        capability_profile=CapabilityProfile(
            profile_id="fixture-profile", model_requested="fixture-model", variant_requested="high",
            parameter_binding="top_level", token_limit_parameter="max_completion_tokens",
        ),
        sync_client=SimpleNamespace(chat=SimpleNamespace(completions=completions)),
        async_client=SimpleNamespace(chat=SimpleNamespace(completions=completions)),
    )
    client.chat([{"role": "user", "content": "{}"}], caller="fixture")
    assert completions.calls[0]["max_completion_tokens"] == 64
    assert completions.calls[0]["reasoning_effort"] == "high"
    assert "max_tokens" not in completions.calls[0]


@pytest.mark.asyncio
async def test_responses_profile_uses_max_output_tokens_sync_and_async() -> None:
    class Responses:
        def __init__(self):
            self.calls = []

        def create(self, **kwargs):
            self.calls.append(kwargs)
            return SimpleNamespace(
                output_text="{}", usage=None, model="fixture-model"
            )

    class AsyncResponses:
        def __init__(self):
            self.calls = []

        async def create(self, **kwargs):
            self.calls.append(kwargs)
            return SimpleNamespace(
                output_text="{}", usage=None, model="fixture-model"
            )

    responses = Responses()
    async_responses = AsyncResponses()
    config = ChatModelConfig(
        adapter="openai_compatible",
        provider_id="fixture",
        api_key="fixture-secret",
        model="fixture-model",
        reasoning_effort="high",
        max_tokens=64,
        request_protocol="responses",
    )
    profile = CapabilityProfile(
        profile_id="responses-profile",
        model_requested="fixture-model",
        variant_requested="high",
        protocol="responses",
        parameter_binding="responses_reasoning",
        token_limit_parameter="max_completion_tokens",
        supports_store=True,
    )
    client = OpenAICompatibleChatClient(
        config,
        enforce_runtime_boundary=False,
        capability_profile=profile,
        sync_client=SimpleNamespace(responses=responses),
        async_client=SimpleNamespace(responses=async_responses),
    )

    sync_result = client.chat(
        [{"role": "user", "content": "{}"}], caller="fixture"
    )
    async_result = await client.achat(
        [{"role": "user", "content": "{}"}], caller="fixture"
    )

    for call in (responses.calls[0], async_responses.calls[0]):
        assert call["max_output_tokens"] == 64
        assert call["reasoning"] == {"effort": "high"}
        assert call["store"] is False
        assert "max_tokens" not in call
        assert "max_completion_tokens" not in call
    assert sync_result.raw_metadata["token_limit_parameter"] == "max_output_tokens"
    assert async_result.raw_metadata["token_limit_parameter"] == "max_output_tokens"
