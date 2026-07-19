from types import SimpleNamespace

import pytest

from fire_agent_demo.shared.llm.capabilities import CapabilityProfile, profile_from_record
from fire_agent_demo.shared.llm.probe import attempt_sdk_capability_probe


@pytest.mark.parametrize(
    ("token_parameter", "expected_key"),
    [
        ("max_completion_tokens", "max_completion_tokens"),
        ("max_tokens", "max_tokens"),
    ],
)
def test_chat_token_parameter_probe_sends_selected_key(token_parameter, expected_key) -> None:
    captured: dict = {}

    class Completions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                id="rid",
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content='{"probe":"ok"}'),
                        finish_reason="stop",
                    )
                ],
                usage=None,
                model="fixture-model",
            )

    result = attempt_sdk_capability_probe(
        model="fixture-model",
        variant="medium",
        protocol="chat_completions",
        reasoning_binding="none",
        token_limit_parameter=token_parameter,
        temperature_mode="omit",
        store_mode="omit",
        base_url="https://agent.invalid/v1",
        api_key="fixture-secret",
        provider_id="fixture",
        sync_client=SimpleNamespace(chat=SimpleNamespace(completions=Completions())),
    )

    assert result.supported is True
    assert result.usage_available is False
    assert expected_key in captured
    other = "max_tokens" if expected_key == "max_completion_tokens" else "max_completion_tokens"
    assert other not in captured


def test_responses_token_parameter_uses_max_output_tokens() -> None:
    captured: dict = {}

    class Responses:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(
                id="rid",
                output_text='{"probe":"ok"}',
                usage={"input_tokens": 1, "output_tokens": 1},
                model="fixture-model",
            )

    result = attempt_sdk_capability_probe(
        model="fixture-model",
        variant="high",
        protocol="responses",
        reasoning_binding="responses_reasoning",
        token_limit_parameter="max_output_tokens",
        temperature_mode="temperature=0",
        store_mode="store=false",
        base_url="https://agent.invalid/v1",
        api_key="fixture-secret",
        provider_id="fixture",
        sync_client=SimpleNamespace(responses=Responses()),
    )

    assert result.supported is True
    assert captured["max_output_tokens"] == 64
    assert captured["reasoning"] == {"effort": "high"}
    assert "max_tokens" not in captured
    assert "max_completion_tokens" not in captured

    profile = profile_from_record(result.to_public_dict())
    assert isinstance(profile, CapabilityProfile)
    assert profile.token_limit_parameter == "max_output_tokens"
    assert profile.protocol == "responses"
