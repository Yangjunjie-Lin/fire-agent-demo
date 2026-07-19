from types import SimpleNamespace

from fire_agent_demo.shared.llm.client import OpenAICompatibleChatClient
from fire_agent_demo.shared.llm.config import ChatModelConfig


def test_store_false_is_only_sent_when_frozen_profile_supports_it() -> None:
    class Completions:
        def __init__(self):
            self.calls = []

        def create(self, **kwargs):
            self.calls.append(kwargs)
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="{}"), finish_reason="stop")],
                usage=None,
                model="fixture-model",
            )

    completions = Completions()
    client = OpenAICompatibleChatClient(
        ChatModelConfig(
            adapter="openai_compatible", provider_id="fixture", api_key="fixture-secret", model="fixture-model"
        ),
        enforce_runtime_boundary=False,
        sync_client=SimpleNamespace(chat=SimpleNamespace(completions=completions)),
        async_client=SimpleNamespace(chat=SimpleNamespace(completions=completions)),
    )
    client.chat([{"role": "user", "content": "{}"}], caller="fixture")
    assert "store" not in completions.calls[0]
