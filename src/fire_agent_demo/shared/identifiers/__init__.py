"""Shared validation for canonical identifiers crossing stage boundaries."""

from __future__ import annotations

import re
from typing import Any


_CANONICAL_ID = re.compile(r"^[A-Za-z][A-Za-z0-9_.:-]{0,127}$")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_INVISIBLE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]")


def validate_canonical_identifier(value: Any, *, field: str = "id") -> str:
    """Return a canonical identifier or raise ``ValueError`` deterministically."""

    identifier = str(value or "")
    if (
        not _CANONICAL_ID.fullmatch(identifier)
        or _INVISIBLE.search(identifier)
        or _CONTROL.search(identifier)
    ):
        raise ValueError(f"invalid canonical {field}")
    return identifier


__all__ = ["validate_canonical_identifier"]
