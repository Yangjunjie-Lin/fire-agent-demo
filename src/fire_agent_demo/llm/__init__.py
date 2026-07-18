"""Deprecated shared LLM transport import path."""

from fire_agent_demo.compatibility import warn_deprecated_import

warn_deprecated_import("fire_agent_demo.llm", "fire_agent_demo.shared.llm")

from fire_agent_demo.shared.llm import (
    AsyncChatModelClient,
    ChatModelClient,
    ChatModelConfig,
    ChatModelResponse,
    OpenAICompatibleChatClient,
    SyncChatModelClient,
    create_chat_model_client,
    load_chat_model_config,
    sanitize_public_metadata,
)

__all__ = [
    "AsyncChatModelClient",
    "ChatModelClient",
    "ChatModelConfig",
    "ChatModelResponse",
    "OpenAICompatibleChatClient",
    "SyncChatModelClient",
    "create_chat_model_client",
    "load_chat_model_config",
    "sanitize_public_metadata",
]
