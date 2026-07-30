from types import SimpleNamespace

import httpx
import pytest

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.providers.anthropic_compatible_judge import (
    AnthropicCompatibleJudge,
    AnthropicJudgeTransportError,
    MalformedJudgeJSONError,
)


class _Response:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class _Client:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    def post(self, path, json):
        self.calls.append((path, json))
        return _Response(self.payload)


class _AsyncClient(_Client):
    async def post(self, path, json):
        return super().post(path, json)


def _config():
    return {
        "provider_id": "judge-fixture",
        "model": "judge-model",
        "temperature": 0,
        "max_tokens": 128,
        "api_key_env": "DEEPEVAL_JUDGE_API_KEY",
        "base_url_env": "DEEPEVAL_JUDGE_BASE_URL",
    }


def test_anthropic_sync_async_schema_aware_transport() -> None:
    client = _Client({"model": "judge-model", "content": [{"type": "text", "text": '{"score": 0.8}'}]})
    async_client = _AsyncClient(client.payload)
    judge = AnthropicCompatibleJudge(_config(), client=client, async_client=async_client)

    class Schema:
        def __init__(self, score):
            self.score = score

    assert judge.generate("score", schema=Schema).score == 0.8

    import asyncio

    assert asyncio.run(judge.a_generate("score", schema=Schema)).score == 0.8
    assert client.calls[0][0] == "messages"
    assert client.calls[0][1]["temperature"] == 0


def test_anthropic_malformed_json_is_explicit_error() -> None:
    client = _Client({"model": "judge-model", "content": [{"type": "text", "text": "not-json"}]})
    judge = AnthropicCompatibleJudge(_config(), client=client, async_client=_AsyncClient(client.payload))
    with pytest.raises(MalformedJudgeJSONError, match="malformed_judge_json"):
        judge.generate("score", schema=dict)


@pytest.mark.parametrize(
    "content",
    [
        '```json\n{"score": 0.8}\n```',
        'Here is the score:\n{"score": 0.8}\nEnd.',
    ],
)
def test_anthropic_coerces_fenced_or_wrapped_json(content: str) -> None:
    client = _Client({"model": "judge-model", "content": [{"type": "text", "text": content}]})
    judge = AnthropicCompatibleJudge(_config(), client=client, async_client=_AsyncClient(client.payload))

    class Schema:
        def __init__(self, score):
            self.score = score

    assert judge.generate("score", schema=Schema).score == 0.8


def test_anthropic_judge_cannot_read_agent_key(monkeypatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "agent-secret-must-not-be-read")
    monkeypatch.delenv("DEEPEVAL_JUDGE_API_KEY", raising=False)
    monkeypatch.setenv("DEEPEVAL_JUDGE_BASE_URL", "https://judge.invalid/v1")
    with pytest.raises(ValueError, match="DEEPEVAL_JUDGE_API_KEY") as captured:
        AnthropicCompatibleJudge(_config()).load_model()
    assert "agent-secret-must-not-be-read" not in str(captured.value)


class _StatusResponse(_Response):
    def __init__(self, status_code):
        super().__init__({"error": "private provider body"})
        self.status_code = status_code

    def raise_for_status(self):
        request = httpx.Request("POST", "https://judge.invalid/v1/messages")
        response = httpx.Response(self.status_code, request=request)
        raise httpx.HTTPStatusError("private provider body", request=request, response=response)


def test_anthropic_status_errors_are_classified_without_provider_body() -> None:
    client = _Client({})
    client.post = lambda path, json: _StatusResponse(429)
    judge = AnthropicCompatibleJudge(
        _config(), client=client, async_client=_AsyncClient({})
    )
    with pytest.raises(AnthropicJudgeTransportError) as captured:
        judge.generate("score")
    assert captured.value.error_type == "rate_limit"
    assert captured.value.retryable is True
    assert "private provider body" not in str(captured.value)
