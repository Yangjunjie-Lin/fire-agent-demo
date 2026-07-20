from types import SimpleNamespace

from fire_agent_demo.shared.llm.client import OpenAICompatibleChatClient
from fire_agent_demo.shared.llm.config import ChatModelConfig


def test_response_model_mismatch_is_audit_metadata_not_an_identity_claim() -> None:
    completions = SimpleNamespace(
        create=lambda **kwargs: SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="{}"), finish_reason="stop")],
            usage=None,
            model="proxy-alias",
        )
    )
    client = OpenAICompatibleChatClient(
        ChatModelConfig(adapter="openai_compatible", provider_id="fixture", api_key="fixture-secret", model="requested"),
        enforce_runtime_boundary=False,
        sync_client=SimpleNamespace(chat=SimpleNamespace(completions=completions)),
        async_client=SimpleNamespace(chat=SimpleNamespace(completions=completions)),
    )
    result = client.chat([{"role": "user", "content": "{}"}], caller="fixture")
    assert result.raw_metadata["model_identity_match"] is False
    assert result.raw_metadata["provider_identity_verified"] is False
