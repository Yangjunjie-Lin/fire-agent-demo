from types import SimpleNamespace

from fire_agent_demo.shared.llm.probe import attempt_sdk_capability_probe


def test_top_level_reasoning_rejected_before_http() -> None:
    class Completions:
        def create(self, **kwargs):
            if "reasoning_effort" in kwargs:
                raise TypeError("unexpected keyword argument 'reasoning_effort'")
            raise AssertionError("top_level rejection should not fall through")

    result = attempt_sdk_capability_probe(
        model="fixture-model",
        variant="high",
        protocol="chat_completions",
        reasoning_binding="top_level",
        token_limit_parameter="max_completion_tokens",
        temperature_mode="temperature=0",
        store_mode="store=false",
        base_url="https://agent.invalid/v1",
        api_key="fixture-secret",
        provider_id="fixture",
        sync_client=SimpleNamespace(chat=SimpleNamespace(completions=Completions())),
    )

    assert result.sdk_call_constructed is True
    assert result.sdk_parameter_accepted is False
    assert result.http_request_sent is False
    assert result.supported is False
    assert result.error_type == "sdk_parameter_rejected"


def test_top_level_reasoning_accepted_and_supported() -> None:
    class Completions:
        def create(self, **kwargs):
            assert kwargs["reasoning_effort"] == "high"
            assert "extra_body" not in kwargs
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
        variant="high",
        protocol="chat_completions",
        reasoning_binding="top_level",
        token_limit_parameter="max_tokens",
        temperature_mode="temperature=0",
        store_mode="omit",
        base_url="https://agent.invalid/v1",
        api_key="fixture-secret",
        provider_id="fixture",
        sync_client=SimpleNamespace(chat=SimpleNamespace(completions=Completions())),
    )

    assert result.sdk_parameter_accepted is True
    assert result.http_request_sent is True
    assert result.endpoint_response_accepted is True
    assert result.response_schema_valid is True
    assert result.supported is True
    assert result.model_identity_match is True
