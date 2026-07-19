import httpx
import openai

from scripts.evaluation.live_models.probe_agent_endpoint import probe_agent_endpoint


CATALOG = "configs/providers/ainsv_openai_compatible.example.yaml"
ENVIRONMENT = {
    "LLM_BASE_URL": "https://agent.invalid/v1",
    "LLM_API_KEY": "agent-fixture-credential",
}


def test_capability_manifest_contains_sdk_version(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            request=request,
            json={
                "id": "response-id",
                "object": "chat.completion",
                "created": 0,
                "model": "gpt-5.6",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": '{"probe":"ok"}'},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 1,
                    "completion_tokens": 1,
                    "total_tokens": 2,
                },
            },
        )

    result = probe_agent_endpoint(
        provider_config=CATALOG,
        models=["gpt-5.6"],
        variants=["medium"],
        output=tmp_path / "capabilities.json",
        confirm_paid_run=True,
        transport=httpx.MockTransport(handler),
        environment=ENVIRONMENT,
    )

    assert result["sdk_version"] == openai.__version__
    assert result["records"][0]["sdk_version"] == openai.__version__
