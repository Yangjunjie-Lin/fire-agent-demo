from types import SimpleNamespace

from fire_agent_demo.shared.llm.probe import attempt_sdk_capability_probe


def test_temperature_zero_is_sent() -> None:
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
                usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                model="fixture-model",
            )

    result = attempt_sdk_capability_probe(
        model="fixture-model",
        variant="low",
        protocol="chat_completions",
        reasoning_binding="none",
        token_limit_parameter="max_tokens",
        temperature_mode="temperature=0",
        store_mode="omit",
        base_url="https://agent.invalid/v1",
        api_key="fixture-secret",
        provider_id="fixture",
        sync_client=SimpleNamespace(chat=SimpleNamespace(completions=Completions())),
    )

    assert result.supported is True
    assert captured["temperature"] == 0
    assert result.temperature_mode == "temperature=0"


def test_temperature_omit_skips_parameter() -> None:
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
                usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                model="fixture-model",
            )

    result = attempt_sdk_capability_probe(
        model="fixture-model",
        variant="low",
        protocol="chat_completions",
        reasoning_binding="none",
        token_limit_parameter="max_tokens",
        temperature_mode="omit",
        store_mode="omit",
        base_url="https://agent.invalid/v1",
        api_key="fixture-secret",
        provider_id="fixture",
        sync_client=SimpleNamespace(chat=SimpleNamespace(completions=Completions())),
    )

    assert result.supported is True
    assert "temperature" not in captured
    assert result.to_public_dict()["temperature_supported"] is False
