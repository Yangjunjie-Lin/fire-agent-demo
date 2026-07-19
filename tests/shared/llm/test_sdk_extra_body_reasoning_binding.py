from types import SimpleNamespace

from fire_agent_demo.shared.llm.probe import attempt_sdk_capability_probe


def test_extra_body_reasoning_succeeds_when_top_level_unavailable() -> None:
    class Completions:
        def create(self, **kwargs):
            assert "reasoning_effort" not in kwargs
            extra = kwargs.get("extra_body") or {}
            assert extra.get("reasoning_effort") == "max"
            return SimpleNamespace(
                id="rid",
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content='{"probe":"ok"}'),
                        finish_reason="stop",
                    )
                ],
                usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                model="proxy-alias",
            )

    result = attempt_sdk_capability_probe(
        model="fixture-model",
        variant="max",
        protocol="chat_completions",
        reasoning_binding="extra_body",
        token_limit_parameter="max_completion_tokens",
        temperature_mode="temperature=0",
        store_mode="store=false",
        base_url="https://agent.invalid/v1",
        api_key="fixture-secret",
        provider_id="fixture",
        sync_client=SimpleNamespace(chat=SimpleNamespace(completions=Completions())),
    )

    assert result.sdk_parameter_accepted is True
    assert result.http_request_sent is True
    assert result.endpoint_response_accepted is True
    assert result.supported is True
    assert result.model_identity_match is False
    assert result.provider_identity_verified is False
