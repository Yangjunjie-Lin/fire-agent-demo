"""Canonical identifier validation shared by output contracts."""

from __future__ import annotations

import re
from typing import Any

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]")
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


__all__ = ["SanitizationError", "validate_canonical_id"]
