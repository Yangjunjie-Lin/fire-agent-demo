from __future__ import annotations

import pytest

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.providers.mock_judge import MockJudge
from fire_agent_demo.control_planes.evaluation.real_comparison_v1.judge import (
    AuditedDeepEvalJudge,
    JudgeEndpoint,
)
from fire_agent_demo.runtime.stages.context.evidence.retrieval.embeddings import APIEmbeddingProvider
from fire_agent_demo.shared.llm.client import MockChatModelClient, OpenAICompatibleChatClient
from fire_agent_demo.shared.llm.config import ChatModelConfig
from fire_agent_demo.shared.offline_guard import OFFLINE_METHOD_REPRODUCTION_ENV


def _config(adapter: str) -> ChatModelConfig:
    return ChatModelConfig(
        adapter=adapter,
        provider_id="offline-test",
        api_key="x" * 16,
        model="offline-test-model",
        base_url="https://example.invalid/v1",
    )


def test_network_llm_construction_fails_before_client_creation(monkeypatch):
    monkeypatch.setenv(OFFLINE_METHOD_REPRODUCTION_ENV, "1")
    with pytest.raises(RuntimeError, match="prohibited"):
        OpenAICompatibleChatClient(_config("openai_compatible"), enforce_runtime_boundary=False)


def test_mock_llm_call_is_also_prohibited(monkeypatch):
    monkeypatch.setenv(OFFLINE_METHOD_REPRODUCTION_ENV, "1")
    client = MockChatModelClient(_config("mock"))
    with pytest.raises(RuntimeError, match="prohibited"):
        client.chat([{"role": "user", "content": "x"}], caller="agent_brain")


def test_deepeval_judge_call_is_prohibited(monkeypatch):
    monkeypatch.setenv(OFFLINE_METHOD_REPRODUCTION_ENV, "1")
    with pytest.raises(RuntimeError, match="prohibited"):
        MockJudge().evaluate("metric", {})
    endpoint = JudgeEndpoint(
        protocol="openai_chat_completions",
        provider_id="offline-test",
        base_url="https://example.invalid/v1",
        api_key="x" * 16,
        model="offline-test-model",
        fallback_used=False,
        same_provider_judge=False,
        same_model_judge_bias=False,
    )
    with pytest.raises(RuntimeError, match="prohibited"):
        AuditedDeepEvalJudge(endpoint)


def test_remote_embedding_call_is_prohibited(monkeypatch):
    monkeypatch.setenv(OFFLINE_METHOD_REPRODUCTION_ENV, "1")
    provider = APIEmbeddingProvider(
        lambda texts: [[0.0] for _ in texts],
        model_name="remote",
        version="1",
        model_hash="none",
        dimension=1,
    )
    with pytest.raises(RuntimeError, match="prohibited"):
        provider.embed(["must not be sent"])
