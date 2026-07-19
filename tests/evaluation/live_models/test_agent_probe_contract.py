import json

import httpx
import pytest

from scripts.evaluation.live_models.probe_agent_endpoint import probe_agent_endpoint


CATALOG = "configs/providers/ainsv_openai_compatible.example.yaml"
ENVIRONMENT = {
    "LLM_BASE_URL": "https://agent.invalid/v1",
    "LLM_API_KEY": "agent-fixture-credential",
}


def _response(request: httpx.Request, status_code: int) -> httpx.Response:
    return httpx.Response(
        status_code,
        request=request,
        json=(
            {
                "id": "response-id",
                "model": "provider-alias",
                "choices": [
                    {
                        "message": {"content": '{"probe":"ok"}'},
                        "finish_reason": "stop",
                    }
                ],
            }
            if status_code == 200
            else {"error": "provider body must not be persisted"}
        ),
    )


def test_agent_probe_freezes_successful_extra_body_sdk_binding(tmp_path) -> None:
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return _response(request, 422 if len(bodies) == 1 else 200)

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
    assert record["parameter_binding"] == "extra_body"
    assert record["variant_requested"] == "max"
    assert record["model_identity_match"] is False
    assert record["provider_identity_verified"] is False
    assert result["budget"]["requests_planned"] == 3
    assert all("extra_body" not in body for body in bodies)
    assert all(body["reasoning_effort"] == "max" for body in bodies)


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
        {"model": "gpt-5.6", "choices": []},
        {
            "model": "gpt-5.6",
            "choices": [{"message": {"content": "not-json"}}],
        },
        {
            "model": "gpt-5.6",
            "choices": [{"message": {"content": '{"probe":"wrong"}'}}],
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
        transport=httpx.MockTransport(handler),
        environment=ENVIRONMENT,
    )

    record = result["records"][0]
    assert record["supported"] is False
    assert record["error_type"] == "malformed_response"
    assert record["error_message_redacted"] == "response_schema_invalid"
