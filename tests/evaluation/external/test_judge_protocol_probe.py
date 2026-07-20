import json

import httpx

from scripts.evaluation.live_models.probe_judge_endpoint import probe_judge_endpoint


def test_judge_probe_reports_unresolved_model_without_guessing(tmp_path) -> None:
    output = tmp_path / "judge.json"
    result = probe_judge_endpoint(output=output, environment={"DEEPEVAL_JUDGE_BASE_URL": "https://judge.invalid/v1"})
    assert result["protocol_result"] == "judge_model_unresolved"
    assert result["selected_adapter"] is None
    assert "judge" not in json.dumps(result).lower() or "judge_model_unresolved" in json.dumps(result)


def test_judge_probe_uses_explicit_model_and_redacts_errors(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, request=request, json={"error": "secret body"})

    output = tmp_path / "judge.json"
    result = probe_judge_endpoint(
        output=output,
        judge_model="explicit-judge",
        dry_run=False,
        confirm_paid_run=True,
        sync_transport=httpx.MockTransport(handler),
        async_transport=httpx.MockTransport(handler),
        environment={
            "DEEPEVAL_JUDGE_BASE_URL": "https://judge.invalid/v1",
            "DEEPEVAL_JUDGE_API_KEY": "judge-secret-fixture",
        },
    )
    text = json.dumps(result)
    assert result["protocol_result"] == "authentication_failure"
    assert result["exit_status"] == "authentication_failure"
    assert "judge-secret-fixture" not in text


def test_judge_probe_resume_does_not_repeat_completed_protocols(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/messages"):
            payload = {
                "model": "explicit-judge",
                "content": [
                    {
                        "type": "text",
                        "text": '{"score":1,"reason":"ok"}',
                    }
                ],
            }
        else:
            payload = {
                "model": "explicit-judge",
                "choices": [
                    {
                        "message": {
                            "content": '{"score":1,"reason":"ok"}'
                        }
                    }
                ],
            }
        return httpx.Response(200, request=request, json=payload)

    output = tmp_path / "judge.json"
    environment = {
        "DEEPEVAL_JUDGE_BASE_URL": "https://judge.invalid/v1",
        "DEEPEVAL_JUDGE_API_KEY": "judge-secret-fixture",
    }
    first = probe_judge_endpoint(
        output=output,
        judge_model="explicit-judge",
        confirm_paid_run=True,
        sync_transport=httpx.MockTransport(handler),
        async_transport=httpx.MockTransport(handler),
        environment=environment,
    )

    def unexpected_handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"resume repeated request: {request.url}")

    resumed = probe_judge_endpoint(
        output=output,
        judge_model="explicit-judge",
        confirm_paid_run=True,
        resume=True,
        sync_transport=httpx.MockTransport(unexpected_handler),
        async_transport=httpx.MockTransport(unexpected_handler),
        environment=environment,
    )

    assert first["selected_adapter"] == "openai_compatible"
    assert resumed["records"] == first["records"]
    assert resumed["budget"]["requests_sent"] == 4
