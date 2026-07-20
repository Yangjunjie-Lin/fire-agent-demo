import httpx

from scripts.evaluation.live_models.probe_agent_endpoint import (
    _exit_code_for_result,
    probe_agent_endpoint,
)


CATALOG = "configs/providers/ainsv_openai_compatible.example.yaml"
ENVIRONMENT = {
    "LLM_BASE_URL": "https://agent.invalid/v1",
    "LLM_API_KEY": "agent-fixture-credential",
}


def test_all_capabilities_unsupported_exit_code(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422,
            request=request,
            json={"error": "provider body must not be persisted"},
        )

    result = probe_agent_endpoint(
        provider_config=CATALOG,
        models=["gpt-5.6"],
        variants=["medium"],
        output=tmp_path / "capabilities.json",
        confirm_paid_run=True,
        max_requests=64,
        transport=httpx.MockTransport(handler),
        environment=ENVIRONMENT,
    )

    assert result["exit_status"] == "all_unsupported"
    assert result["records"][0]["supported"] is False
    assert _exit_code_for_result(result) == 2


def test_budget_exhausted_before_success_exit_code(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            422,
            request=request,
            json={"error": "provider body must not be persisted"},
        )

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

    assert result["exit_status"] == "budget_exhausted"
    assert _exit_code_for_result(result) == 4
