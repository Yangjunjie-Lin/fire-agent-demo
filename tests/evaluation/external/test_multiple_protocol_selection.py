"""Judge probe must prefer openai_compatible when multiple protocols work."""

from __future__ import annotations

import httpx

from scripts.evaluation.live_models.probe_judge_endpoint import probe_judge_endpoint


def test_multiple_supported_protocols_select_openai_compatible(tmp_path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/messages"):
            payload = {
                "model": "explicit-judge",
                "content": [{"type": "text", "text": '{"score":1,"reason":"ok"}'}],
            }
        else:
            payload = {
                "model": "explicit-judge",
                "choices": [
                    {"message": {"content": '{"score":1,"reason":"ok"}'}}
                ],
            }
        return httpx.Response(200, request=request, json=payload)

    result = probe_judge_endpoint(
        output=tmp_path / "judge.json",
        judge_model="explicit-judge",
        confirm_paid_run=True,
        sync_transport=httpx.MockTransport(handler),
        async_transport=httpx.MockTransport(handler),
        environment={
            "DEEPEVAL_JUDGE_BASE_URL": "https://judge.invalid/v1",
            "DEEPEVAL_JUDGE_API_KEY": "judge-secret-fixture",
        },
    )
    assert result["multiple_protocols_supported"] is True
    assert result["selected_adapter"] == "openai_compatible"
    assert result["protocol_result"] == "resolved"
