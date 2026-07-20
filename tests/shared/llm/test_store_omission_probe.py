from types import SimpleNamespace

from fire_agent_demo.shared.llm.probe import attempt_sdk_capability_probe


def test_store_false_is_sent_when_mode_requests_it() -> None:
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
        store_mode="store=false",
        base_url="https://agent.invalid/v1",
        api_key="fixture-secret",
        provider_id="fixture",
        sync_client=SimpleNamespace(chat=SimpleNamespace(completions=Completions())),
    )

    assert result.supported is True
    assert captured["store"] is False
    assert result.to_public_dict()["supports_store"] is True


def test_store_omit_skips_parameter() -> None:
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
    assert "store" not in captured
    assert result.to_public_dict()["supports_store"] is False
