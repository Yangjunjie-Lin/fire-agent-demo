from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from openai import APIConnectionError, APIStatusError, APITimeoutError

from fire_agent_demo.shared.llm.client import OpenAICompatibleChatClient
from fire_agent_demo.shared.llm.config import ChatModelConfig
from fire_agent_demo.shared.llm.contracts import (
    ChatModelClient,
    ChatModelAPIStatusError,
    ChatModelConnectionError,
    ChatModelResponseError,
    ChatModelTimeoutError,
)
from fire_agent_demo.shared.llm.factory import create_chat_model_client


class _Completions:
    def __init__(self, value: Any = None, error: Exception | None = None) -> None:
        self.value = value
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.value


class _AsyncCompletions:
    async def create(self, **kwargs: Any) -> Any:
        del kwargs
        raise AssertionError("async client is not used by sync transport tests")


def _client(
    completions: _Completions,
    **config_overrides: Any,
) -> OpenAICompatibleChatClient:
    values = {
        "adapter": "openai_compatible",
        "provider_id": "fixture-provider",
        "api_key": "fixture-key-never-sent",
        "model": "fixture-model",
    }
    values.update(config_overrides)
    sync = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    asynchronous = SimpleNamespace(
        chat=SimpleNamespace(completions=_AsyncCompletions())
    )
    return OpenAICompatibleChatClient(
        ChatModelConfig(**values),
        enforce_runtime_boundary=False,
        sync_client=sync,
        async_client=asynchronous,
    )


def _response(content: Any = "fixture content") -> Any:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=content),
                finish_reason="stop",
            )
        ],
        usage=SimpleNamespace(
            model_dump=lambda: {
                "prompt_tokens": 3,
                "completion_tokens": 4,
                "total_tokens": 7,
            }
        ),
        model="served-model",
        _request_id="request-fixture",
    )


def test_non_stream_response_usage_and_identity_are_stable() -> None:
    completions = _Completions(_response())
    result = _client(completions).chat(
        [{"role": "user", "content": "hello"}],
        caller="fixture",
    )
    assert result.content == "fixture content"
    assert result.adapter == "openai_compatible"
    assert result.provider_id == "fixture-provider"
    assert result.model == "served-model"
    assert result.usage == {
        "prompt_tokens": 3,
        "completion_tokens": 4,
        "total_tokens": 7,
    }
    assert result.request_id == "request-fixture"
    assert result.stream is False


def test_stream_response_combines_content_and_extracts_usage() -> None:
    events = [
        SimpleNamespace(
            choices=[
                SimpleNamespace(
                    delta=SimpleNamespace(content="first "),
                    finish_reason=None,
                )
            ],
            usage=None,
            model="served-model",
            _request_id="request-stream",
        ),
        SimpleNamespace(
            choices=[
                SimpleNamespace(
                    delta=SimpleNamespace(content="second"),
                    finish_reason="stop",
                )
            ],
            usage={"total_tokens": 9},
            model="served-model",
        ),
    ]
    result = _client(_Completions(events), stream=True).chat(
        [{"role": "user", "content": "hello"}],
        caller="fixture",
    )
    assert result.content == "first second"
    assert result.usage == {"total_tokens": 9}
    assert result.stream is True
    assert result.request_id == "request-stream"


def test_extra_body_and_bounded_retry_configuration_reach_sdk(monkeypatch) -> None:
    captured: list[dict[str, Any]] = []
    completions = _Completions(_response())

    class Client:
        def __init__(self, **kwargs: Any) -> None:
            captured.append(kwargs)
            self.chat = SimpleNamespace(completions=completions)

    monkeypatch.setattr("fire_agent_demo.shared.llm.client.OpenAI", Client)
    monkeypatch.setattr("fire_agent_demo.shared.llm.client.AsyncOpenAI", Client)
    config = ChatModelConfig(
        adapter="openai_compatible",
        provider_id="fixture-provider",
        api_key="fixture-key-never-sent",
        model="fixture-model",
        max_retries=2,
        extra_body={"enable_thinking": True, "thinking_budget": 200},
    )
    client = OpenAICompatibleChatClient(
        config,
        enforce_runtime_boundary=False,
    )
    assert isinstance(client, ChatModelClient)
    client.chat([{"role": "user", "content": "hello"}], caller="fixture")
    assert [item["max_retries"] for item in captured] == [2, 2]
    assert completions.calls[0]["extra_body"] == {
        "enable_thinking": True,
        "thinking_budget": 200,
    }


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (
            APITimeoutError(request=httpx.Request("POST", "https://example.invalid")),
            ChatModelTimeoutError,
        ),
        (
            APIConnectionError(
                request=httpx.Request("POST", "https://example.invalid")
            ),
            ChatModelConnectionError,
        ),
        (
            APIStatusError(
                "bad status",
                response=httpx.Response(
                    503,
                    request=httpx.Request("POST", "https://example.invalid"),
                ),
                body=None,
            ),
            ChatModelAPIStatusError,
        ),
    ],
)
def test_openai_sdk_errors_are_normalized(error: Exception, expected: type) -> None:
    with pytest.raises(expected) as captured:
        _client(_Completions(error=error)).chat(
            [{"role": "user", "content": "hello"}],
            caller="fixture",
        )
    assert "fixture-key-never-sent" not in str(captured.value)


def test_sdk_403_retries_chat_completions_without_sdk_headers(monkeypatch) -> None:
    error = APIStatusError(
        "forbidden by proxy header policy",
        response=httpx.Response(
            403,
            request=httpx.Request("POST", "https://example.invalid/v1/chat/completions"),
        ),
        body=None,
    )
    captured: dict[str, Any] = {}

    class RawClient:
        def __init__(self, **kwargs: Any) -> None:
            captured["client"] = kwargs

        def __enter__(self) -> "RawClient":
            return self

        def __exit__(self, *args: Any) -> None:
            del args

        def post(self, url: str, **kwargs: Any) -> httpx.Response:
            captured.update({"url": url, **kwargs})
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                headers={"x-request-id": "raw-request"},
                json={
                    "model": "fixture-model",
                    "choices": [
                        {
                            "message": {"content": "raw fallback"},
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 2,
                        "completion_tokens": 3,
                        "total_tokens": 5,
                    },
                },
            )

    monkeypatch.setattr("fire_agent_demo.shared.llm.client.httpx.Client", RawClient)
    result = _client(
        _Completions(error=error),
        base_url="https://example.invalid/v1",
        model="fixture-model",
    ).chat([{"role": "user", "content": "hello"}], caller="fixture")

    assert result.content == "raw fallback"
    assert result.request_id == "raw-request"
    assert captured["url"] == "https://example.invalid/v1/chat/completions"
    assert captured["json"]["stream"] is False
    assert captured["json"]["model"] == "fixture-model"


def test_empty_content_is_stable_but_malformed_response_fails() -> None:
    empty = _client(_Completions(_response(""))).chat(
        [{"role": "user", "content": "hello"}],
        caller="fixture",
    )
    assert empty.content == ""
    with pytest.raises(ChatModelResponseError):
        _client(_Completions(SimpleNamespace(choices=[]))).chat(
            [{"role": "user", "content": "hello"}],
            caller="fixture",
        )


def test_factory_contract_requires_sync_and_async_methods() -> None:
    class SyncOnly:
        def chat(self, messages, *, caller):
            del messages, caller
            raise AssertionError

    assert not isinstance(SyncOnly(), ChatModelClient)

    config = ChatModelConfig(
        adapter="mock",
        provider_id="offline-fixture",
        api_key="",
        model="mock-model",
        extra_body={"mock_content": "stable"},
    )
    client = create_chat_model_client(config)
    assert isinstance(client, ChatModelClient)
    assert callable(client.chat)
    assert callable(client.achat)


def test_mock_sync_and_async_responses_are_identical() -> None:
    config = ChatModelConfig(
        adapter="mock",
        provider_id="offline-fixture",
        api_key="",
        model="mock-model",
        extra_body={"mock_content": "stable"},
    )
    client = create_chat_model_client(config, enforce_runtime_boundary=False)
    messages = [{"role": "user", "content": "hello"}]

    synchronous = client.chat(messages, caller="fixture")
    asynchronous = asyncio.run(client.achat(messages, caller="fixture"))

    assert synchronous == asynchronous
    assert synchronous.content == "stable"


def test_runtime_transport_rejects_non_agent_brain_caller() -> None:
    config = ChatModelConfig(
        adapter="mock",
        provider_id="offline-fixture",
        api_key="",
        model="mock-model",
    )
    client = create_chat_model_client(config)
    with pytest.raises(PermissionError, match="allowed caller: agent_brain"):
        client.chat([], caller="composer")

    accepted = client.chat([], caller="agent_brain")
    assert accepted.status == "ok"
