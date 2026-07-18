"""Deterministic sanitization for the presentation boundary."""

from __future__ import annotations

import re
from typing import Any


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]")
_SCRIPT = re.compile(r"(?is)<\s*/?\s*(?:script|iframe|object|embed|style)[^>]*>")
_HTML = re.compile(r"(?s)<[^>]{0,2048}>")
_MARKDOWN_LINK = re.compile(r"!?\[([^\]]*)\]\((?:javascript:|data:|https?://)[^)]*\)", re.I)
_URL_SECRET = re.compile(
    r"(?i)([?&](?:token|api[_-]?key|secret|password|authorization)=)[^&#\s]+"
)
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}(?![\w.-])")
_PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d .()-]{7,}\d)(?!\w)")
_CANONICAL_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,127}$")


class SanitizationError(ValueError):
    """Raised when a canonical identifier or value cannot be safely represented."""


def validate_canonical_id(value: Any, *, field: str = "id") -> str:
    identifier = str(value or "")
    if not _CANONICAL_ID.fullmatch(identifier):
        raise SanitizationError(f"invalid canonical {field}")
    if _INVISIBLE.search(identifier) or _CONTROL.search(identifier):
        raise SanitizationError(f"invalid canonical {field}")
    return identifier


def sanitize_display_text(value: Any, *, max_length: int = 256) -> tuple[str, list[str]]:
    text = str(value or "")
    changes: list[str] = []
    operations = (
        (_ANSI, "", "ansi_escape_removed"),
        (_CONTROL, "", "control_character_removed"),
        (_INVISIBLE, "", "invisible_unicode_removed"),
        (_SCRIPT, "", "active_markup_removed"),
        (_HTML, "", "html_removed"),
    )
    for pattern, replacement, reason in operations:
        updated = pattern.sub(replacement, text)
        if updated != text:
            changes.append(reason)
            text = updated
    updated = _MARKDOWN_LINK.sub(r"\1", text)
    if updated != text:
        changes.append("markdown_link_removed")
        text = updated
    updated = _URL_SECRET.sub(r"\1[REDACTED]", text)
    if updated != text:
        changes.append("url_secret_redacted")
        text = updated
    updated = _EMAIL.sub("[REDACTED_EMAIL]", text)
    if updated != text:
        changes.append("email_redacted")
        text = updated
    updated = _PHONE.sub("[REDACTED_PHONE]", text)
    if updated != text:
        changes.append("phone_redacted")
        text = updated
    text = " ".join(text.split())
    if len(text) > max_length:
        text = text[:max_length].rstrip()
        changes.append("length_bounded")
    return text, sorted(set(changes))


def json_safe_metadata(value: Any, *, depth: int = 0) -> Any:
    """Return bounded JSON metadata and reject recursive/non-finite structures."""

    if depth > 16:
        raise SanitizationError("metadata maximum depth exceeded")
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        if value != value or value in {float("inf"), float("-inf")}:
            raise SanitizationError("metadata contains non-finite number")
        return value
    if isinstance(value, list):
        return [json_safe_metadata(item, depth=depth + 1) for item in value]
    if isinstance(value, dict):
        return {
            str(key): json_safe_metadata(item, depth=depth + 1)
            for key, item in value.items()
        }
    raise SanitizationError("metadata contains non-JSON value")


def audit_rendered_text(value: str, *, max_length: int) -> dict[str, Any]:
    reason_codes: list[str] = []
    checks = (
        (_ANSI, "ansi_escape"),
        (_CONTROL, "control_character"),
        (_INVISIBLE, "invisible_unicode"),
        (_SCRIPT, "active_markup"),
        (_HTML, "html_markup"),
        (_MARKDOWN_LINK, "markdown_link"),
        (_URL_SECRET, "url_secret"),
        (_EMAIL, "email"),
        (_PHONE, "phone"),
    )
    for pattern, reason in checks:
        if pattern.search(value):
            reason_codes.append(reason)
    if len(value) > max_length:
        reason_codes.append("output_length_exceeded")
    return {
        "valid": not reason_codes,
        "reason_codes": sorted(reason_codes),
        "output_length": len(value),
        "max_output_length": max_length,
        "real_world_execution_allowed": False,
    }


__all__ = [
    "SanitizationError",
    "audit_rendered_text",
    "json_safe_metadata",
    "sanitize_display_text",
    "validate_canonical_id",
]
