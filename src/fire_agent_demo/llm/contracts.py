"""Provider-neutral contracts and errors for chat model integrations."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Any, Protocol


@dataclass(frozen=True, slots=True)
class ChatModelResponse:
    """Stable response returned by every chat-model adapter."""

    status: str
    adapter: str
    provider_id: str
    model: str
    content: str
    usage: dict[str, Any] | None
    stream: bool
    request_id: str | None = None
    raw_metadata: dict[str, Any] = field(default_factory=dict)


class ChatModelClient(Protocol):
    """The only chat contract consumed by model-backed application code."""

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        caller: str,
    ) -> ChatModelResponse:
        ...


class ChatModelError(RuntimeError):
    """Secret-safe, adapter-neutral model error."""

    status = "provider_error"
    retryable = False

    def __init__(
        self,
        message: str,
        *,
        request_id: str | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.request_id = request_id
        self.status_code = status_code


class ChatModelTimeoutError(ChatModelError):
    status = "timeout"
    retryable = True


class ChatModelConnectionError(ChatModelError):
    status = "connection_error"
    retryable = True


class ChatModelAPIStatusError(ChatModelError):
    status = "api_status_error"

    def __init__(
        self,
        message: str,
        *,
        request_id: str | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(
            message,
            request_id=request_id,
            status_code=status_code,
        )
        self.retryable = bool(
            status_code == 429 or (status_code is not None and status_code >= 500)
        )


class ChatModelResponseError(ChatModelError):
    status = "malformed_response"


def redact_sensitive_text(
    value: Any,
    *,
    secrets: tuple[str, ...] = (),
) -> str:
    """Remove configured secrets, credential headers, and URL queries."""

    safe = str(value)
    for secret in secrets:
        if secret:
            safe = safe.replace(secret, "[REDACTED]")
    safe = re.sub(r"(https?://[^?\s]+)\?\S+", r"\1?[REDACTED]", safe)
    return re.sub(
        r"(?i)(authorization|api[-_ ]?key)\s*[:=]\s*\S+",
        r"\1=[REDACTED]",
        safe,
    )


__all__ = [
    "ChatModelAPIStatusError",
    "ChatModelClient",
    "ChatModelConnectionError",
    "ChatModelError",
    "ChatModelResponse",
    "ChatModelResponseError",
    "ChatModelTimeoutError",
    "redact_sensitive_text",
]
