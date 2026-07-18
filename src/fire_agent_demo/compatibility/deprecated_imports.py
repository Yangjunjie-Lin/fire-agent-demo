"""Shared helper for zero-logic deprecated import façades."""

from __future__ import annotations

import warnings


def warn_deprecated_import(old: str, new: str) -> None:
    warnings.warn(
        f"{old} is deprecated; import {new} instead",
        DeprecationWarning,
        stacklevel=3,
    )


__all__ = ["warn_deprecated_import"]
