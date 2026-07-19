import json
from types import SimpleNamespace

import httpx
import pytest

from scripts.evaluation.live_models.probe_agent_endpoint import (
    _exit_code_for_result,
    main,
    probe_agent_endpoint,
)


CATALOG = "configs/providers/ainsv_openai_compatible.example.yaml"
ENVIRONMENT = {
    "LLM_BASE_URL": "https://agent.invalid/v1",
    "LLM_API_KEY": "agent-fixture-credential",
}


def _chat_payload(
    *,
    model: str = "provider-alias",
    content: str = '{"probe":"ok"}',
    usage: dict | None = None,
) -> dict:
    payload = {
        "id": "response-id",
        "object": "chat.completion",
        "created": 0,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
    }
    if usage is not None:
        payload["usage"] = usage
    else:
        payload["usage"] = {
            "prompt_tokens": 1,
            "completion_tokens": 1,
            "total_tokens": 2,
        }
    return payload


def _response(request: httpx.Request, status_code: int, payload: dict | None = None) -> httpx.Response:
    if status_code == 200:
        body = payload if payload is not None else _chat_payload()
    else:
        body = {"error": "provider body must not be persisted"}
    return httpx.Response(status_code, request=request, json=body)


def test_agent_probe_freezes_successful_top_level_sdk_binding(tmp_path) -> None:
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return _response(request, 200)

    result = probe_agent_endpoint(
        provider_config=CATALOG,
        models=["gpt-5.6"],
        variants=["max"],
        output=tmp_path / "capabilities.json",
        confirm_paid_run=True,
        max_requests=3,
        transport=httpx.MockTransport(handler),
        environment=ENVIRONMENT,
    )

    record = result["records"][0]
    assert record["supported"] is True
    assert record["reasoning_binding"] == "top_level"
    assert record["parameter_binding"] == "top_level"
    assert record["token_limit_parameter"] == "max_completion_tokens"
    assert record["temperature_mode"] == "temperature=0"
    assert record["store_mode"] == "store=false"
    assert record["sdk_call_constructed"] is True
    assert record["sdk_parameter_accepted"] is True
    assert record["http_request_sent"] is True
    assert record["variant_requested"] == "max"
    assert record["model_identity_match"] is False
    assert record["provider_identity_verified"] is False
    assert result["sdk_version"]
    assert result["budget"]["requests_sent"] == 1
    assert all("extra_body" not in body for body in bodies)
    assert bodies[0]["reasoning_effort"] == "max"
    assert bodies[0]["max_completion_tokens"] == 64
    assert bodies[0]["temperature"] == 0
    assert bodies[0]["store"] is False


def test_agent_probe_freezes_extra_body_when_top_level_sdk_rejected(tmp_path) -> None:
    class Completions:
        def __init__(self) -> None:
            self.calls: list[dict] = []

        def create(self, **kwargs):
            self.calls.append(kwargs)
            if "reasoning_effort" in kwargs:
                raise TypeError("unexpected keyword argument 'reasoning_effort'")
            extra = kwargs.get("extra_body") or {}
            assert extra.get("reasoning_effort") == "max"
            return SimpleNamespace(
                id="response-id",
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content='{"probe":"ok"}'),
                        finish_reason="stop",
                    )
                ],
                usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                model="provider-alias",
            )

    completions = Completions()
    sync_client = SimpleNamespace(
        chat=SimpleNamespace(completions=completions),
        responses=SimpleNamespace(create=lambda **kwargs: (_ for _ in ()).throw(AssertionError(kwargs))),
    )

    result = probe_agent_endpoint(
        provider_config=CATALOG,
        models=["gpt-5.6"],
        variants=["max"],
        output=tmp_path / "capabilities.json",
        confirm_paid_run=True,
        max_requests=32,
        sync_client=sync_client,
        environment=ENVIRONMENT,
    )

    record = result["records"][0]
    assert record["supported"] is True
    assert record["reasoning_binding"] == "extra_body"
    assert record["sdk_parameter_accepted"] is True
    assert record["http_request_sent"] is True
    assert any("reasoning_effort" not in call and (call.get("extra_body") or {}).get("reasoning_effort") == "max" for call in completions.calls)


def test_agent_probe_resume_does_not_repeat_completed_capability(tmp_path) -> None:
    output = tmp_path / "capabilities.json"

    def first_handler(request: httpx.Request) -> httpx.Response:
        return _response(request, 200)

    first = probe_agent_endpoint(
        provider_config=CATALOG,
        models=["gpt-5.6"],
        variants=["medium"],
        output=output,
        confirm_paid_run=True,
        transport=httpx.MockTransport(first_handler),
        environment=ENVIRONMENT,
    )

    def unexpected_handler(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"resume repeated request: {request.url}")

    resumed = probe_agent_endpoint(
        provider_config=CATALOG,
        models=["gpt-5.6"],
        variants=["medium"],
        output=output,
        confirm_paid_run=True,
        resume=True,
        transport=httpx.MockTransport(unexpected_handler),
        environment=ENVIRONMENT,
    )

    assert resumed["records"] == first["records"]
    assert resumed["budget"]["requests_sent"] == first["budget"]["requests_sent"]


@pytest.mark.parametrize("status_code", [401, 403, 404, 409, 429, 500])
def test_agent_probe_redacts_http_failures(tmp_path, status_code) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _response(request, status_code)

    result = probe_agent_endpoint(
        provider_config=CATALOG,
        models=["gpt-5.6"],
        variants=["medium"],
        output=tmp_path / "capabilities.json",
        confirm_paid_run=True,
        transport=httpx.MockTransport(handler),
        environment=ENVIRONMENT,
    )

    serialized = json.dumps(result)
    assert result["records"][0]["supported"] is False
    assert f"HTTP {status_code}" in serialized
    assert "provider body must not be persisted" not in serialized
    assert ENVIRONMENT["LLM_API_KEY"] not in serialized
    if status_code in {401, 403}:
        assert result["exit_status"] == "authentication_failure"
        assert _exit_code_for_result(result) == 3


@pytest.mark.parametrize(
    ("raised", "error_type"),
    [
        (httpx.ReadTimeout("slow endpoint"), "timeout"),
        (httpx.ConnectError("connection failed"), "connection_failure"),
    ],
)
def test_agent_probe_classifies_transport_failures(tmp_path, raised, error_type) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise raised

    result = probe_agent_endpoint(
        provider_config=CATALOG,
        models=["gpt-5.6"],
        variants=["medium"],
        output=tmp_path / "capabilities.json",
        confirm_paid_run=True,
        transport=httpx.MockTransport(handler),
        environment=ENVIRONMENT,
    )

    assert result["records"][0]["error_type"] == error_type


@pytest.mark.parametrize(
    "payload",
    [
        {
            "id": "response-id",
            "object": "chat.completion",
            "created": 0,
            "model": "gpt-5.6",
            "choices": [],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        },
        {
            "id": "response-id",
            "object": "chat.completion",
            "created": 0,
            "model": "gpt-5.6",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "not-json"},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        },
        {
            "id": "response-id",
            "object": "chat.completion",
            "created": 0,
            "model": "gpt-5.6",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": '{"probe":"wrong"}'},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        },
    ],
)
def test_agent_probe_rejects_malformed_or_wrong_probe_content(tmp_path, payload) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, request=request, json=payload)

    result = probe_agent_endpoint(
        provider_config=CATALOG,
        models=["gpt-5.6"],
        variants=["medium"],
        output=tmp_path / "capabilities.json",
        confirm_paid_run=True,
        max_requests=1,
        transport=httpx.MockTransport(handler),
        environment=ENVIRONMENT,
    )

    record = result["records"][0]
    assert record["supported"] is False
    assert record["error_type"] == "malformed_response"
    assert record["error_message_redacted"] == "response_schema_invalid"


def test_agent_probe_main_malformed_config_exit_code(tmp_path) -> None:
    code = main(
        [
            "--provider-config",
            str(tmp_path / "missing.yaml"),
            "--models",
            "gpt-5.6",
            "--variants",
            "medium",
            "--output",
            str(tmp_path / "out.json"),
            "--confirm-paid-run",
        ]
    )
    assert code == 5
