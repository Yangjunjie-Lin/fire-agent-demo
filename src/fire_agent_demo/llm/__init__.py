"""Shared generic chat-model contracts, configuration, and adapters."""

from fire_agent_demo.llm.client import OpenAICompatibleChatClient
from fire_agent_demo.llm.config import (
    ChatModelConfig,
    load_chat_model_config,
    sanitize_public_metadata,
)
from fire_agent_demo.llm.contracts import (
    AsyncChatModelClient,
    ChatModelClient,
    ChatModelResponse,
    SyncChatModelClient,
)
from fire_agent_demo.llm.factory import create_chat_model_client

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
