"""Factories for provider-neutral chat model clients."""

from __future__ import annotations

from fire_agent_demo.shared.llm.client import (
    MockChatModelClient,
    OpenAICompatibleChatClient,
)
from fire_agent_demo.shared.llm.config import (
    MOCK_ADAPTER,
    OPENAI_COMPATIBLE_ADAPTER,
    ChatModelConfig,
)
from fire_agent_demo.shared.llm.contracts import ChatModelClient


def create_chat_model_client(
    config: ChatModelConfig,
    *,
    enforce_runtime_boundary: bool = True,
) -> ChatModelClient:
    if config.adapter == MOCK_ADAPTER:
        return MockChatModelClient(
            config,
            enforce_runtime_boundary=enforce_runtime_boundary,
        )
    if config.adapter == OPENAI_COMPATIBLE_ADAPTER:
        return OpenAICompatibleChatClient(
            config,
            enforce_runtime_boundary=enforce_runtime_boundary,
        )
    raise ValueError(f"unsupported chat model adapter: {config.adapter}")


__all__ = ["create_chat_model_client"]
