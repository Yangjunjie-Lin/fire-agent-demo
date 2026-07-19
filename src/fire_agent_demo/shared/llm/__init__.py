"""Shared generic chat-model contracts, configuration, and adapters."""

from fire_agent_demo.shared.llm.client import OpenAICompatibleChatClient
from fire_agent_demo.shared.llm.capabilities import CapabilityProfile, profile_from_record
from fire_agent_demo.shared.llm.config import (
    ChatModelConfig,
    load_chat_model_config,
    sanitize_public_metadata,
)
from fire_agent_demo.shared.llm.contracts import (
    AsyncChatModelClient,
    ChatModelClient,
    ChatModelResponse,
    SyncChatModelClient,
)
from fire_agent_demo.shared.llm.factory import create_chat_model_client

__all__ = [
    "AsyncChatModelClient",
    "ChatModelClient",
    "ChatModelConfig",
    "CapabilityProfile",
    "ChatModelResponse",
    "OpenAICompatibleChatClient",
    "SyncChatModelClient",
    "create_chat_model_client",
    "load_chat_model_config",
    "profile_from_record",
    "sanitize_public_metadata",
]
