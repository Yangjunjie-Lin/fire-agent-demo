"""Provider-neutral contracts and errors for chat model integrations."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
import re
from typing import Any, Protocol, runtime_checkable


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


class SyncChatModelClient(Protocol):
    """Synchronous half of the provider-neutral chat contract."""

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        caller: str,
    ) -> ChatModelResponse:
        ...


class AsyncChatModelClient(Protocol):
    """Asynchronous half of the provider-neutral chat contract."""

    async def achat(
        self,
        messages: list[dict[str, str]],
        *,
        caller: str,
    ) -> ChatModelResponse:
        ...


@runtime_checkable
class ChatModelClient(
    SyncChatModelClient,
    AsyncChatModelClient,
    Protocol,
):
    """Complete sync/async contract returned by every chat-model factory."""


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
        self.error_type = (
            "authentication_failure"
            if status_code in {401, 403}
            else "rate_limit"
            if status_code == 429
            else "provider_error"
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
    safe = re.sub(
        r"(?i)\b(https?://[^\s?#]+)(?:\?[^\s#]*)?(?:#[^\s]*)?",
        r"\1",
        safe,
    )
    sensitive_label = (
        r"authorization|api[-_ ]?key|apikey|secret|access[-_ ]?token|token|"
        r"credential|password|cookie|session|signature"
    )
    safe = re.sub(
        rf"(?i)\b({sensitive_label})\s*[:=]\s*(?:bearer\s+)?[^\s,;]+",
        r"\1=[REDACTED]",
        safe,
    )
    return re.sub(
        r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+",
        "Bearer [REDACTED]",
        safe,
    )


_SENSITIVE_METADATA_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "secret",
        "token",
        "access_token",
        "authorization",
        "credential",
        "password",
        "cookie",
        "session",
        "signature",
    }
)
_COMPACT_SENSITIVE_METADATA_KEYS = frozenset(
    item.replace("_", "") for item in _SENSITIVE_METADATA_KEYS
)


def _is_sensitive_metadata_key(value: str) -> bool:
    normalized = re.sub(
        r"[^a-z0-9]+",
        "_",
        value.strip().lower(),
    ).strip("_")
    return (
        normalized in _SENSITIVE_METADATA_KEYS
        or normalized.replace("_", "") in _COMPACT_SENSITIVE_METADATA_KEYS
    )


def sanitize_public_metadata(value: Any) -> Any:
    """Recursively return JSON-safe metadata without expanding secret objects."""

    seen: set[int] = set()

    def sanitize(item: Any) -> Any:
        if item is None or isinstance(item, (bool, int, float)):
            return item
        if isinstance(item, str):
            return redact_sensitive_text(item)
        if item.__class__.__name__ == "SecretValue":
            return "[REDACTED]"
        if isinstance(item, Mapping):
            object_id = id(item)
            if object_id in seen:
                return "[RECURSIVE]"
            seen.add(object_id)
            try:
                result: dict[str, Any] = {}
                for raw_key, raw_value in item.items():
                    key = (
                        raw_key
                        if isinstance(raw_key, str)
                        else (
                            f"<{type(raw_key).__module__}."
                            f"{type(raw_key).__qualname__}>"
                        )
                    )
                    result[key] = (
                        "[REDACTED]"
                        if _is_sensitive_metadata_key(key)
                        else sanitize(raw_value)
                    )
                return result
            finally:
                seen.remove(object_id)
        if isinstance(item, (list, tuple)):
            object_id = id(item)
            if object_id in seen:
                return "[RECURSIVE]"
            seen.add(object_id)
            try:
                return [sanitize(child) for child in item]
            finally:
                seen.remove(object_id)
        return f"<{type(item).__module__}.{type(item).__qualname__}>"

    return sanitize(value)


__all__ = [
    "AsyncChatModelClient",
    "ChatModelAPIStatusError",
    "ChatModelClient",
    "ChatModelConnectionError",
    "ChatModelError",
    "ChatModelResponse",
    "ChatModelResponseError",
    "ChatModelTimeoutError",
    "SyncChatModelClient",
    "redact_sensitive_text",
    "sanitize_public_metadata",
]
