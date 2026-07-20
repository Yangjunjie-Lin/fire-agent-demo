import json

from scripts.evaluation.live_models._common import public_error


def test_live_public_error_does_not_include_provider_body() -> None:
    payload = {"error_type": public_error("http_error", status_code=401), "error_message_redacted": "HTTP 401"}
    text = json.dumps(payload)
    assert "api_key" not in text.lower()
    assert "authorization" not in text.lower()
