"""Shared generic chat-model contracts, configuration, and adapters."""

from fire_agent_demo.llm.client import OpenAICompatibleChatClient
from fire_agent_demo.llm.config import ChatModelConfig, load_chat_model_config
from fire_agent_demo.llm.contracts import ChatModelClient, ChatModelResponse
from fire_agent_demo.llm.factory import create_chat_model_client

__all__ = [
    "ChatModelClient",
    "ChatModelConfig",
    "ChatModelResponse",
    "OpenAICompatibleChatClient",
    "create_chat_model_client",
    "load_chat_model_config",
]
