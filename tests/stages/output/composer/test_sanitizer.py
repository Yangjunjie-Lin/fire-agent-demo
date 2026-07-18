from __future__ import annotations

import pytest

from fire_agent_demo.runtime.stages.output.composer.sanitizer import (
    SanitizationError,
    sanitize_display_text,
    validate_canonical_id,
)


@pytest.mark.parametrize(
    "payload",
    [
        "<script>alert(1)</script>",
        "[click](javascript:alert(1))",
        "\x1b[31msecret\x1b[0m",
        "ACT\u200b_INJECTED",
        "safe\u202eunsafe",
        "https://example.test/?token=secret",
        "operator@example.test",
        "+86 138 1234 5678",
    ],
)
def test_untrusted_display_payload_is_sanitized(payload: str) -> None:
    sanitized, audit = sanitize_display_text(payload)
    assert sanitized != payload
    assert audit
    assert "\x1b" not in sanitized
    assert "\u200b" not in sanitized
    assert "\u202e" not in sanitized
    if "token=" in payload:
        assert "secret" not in sanitized.lower()


def test_invisible_canonical_id_fails_closed() -> None:
    with pytest.raises(SanitizationError):
        validate_canonical_id("ACT\u200b_INJECTED", field="action_id")
