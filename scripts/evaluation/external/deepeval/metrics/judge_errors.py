"""External Judge error classification helpers."""
from __future__ import annotations

from typing import Any, Mapping


def is_judge_error(row: Mapping[str, Any]) -> bool:
    return str(row.get("status") or "") == "judge_error" or bool(row.get("judge_error"))


__all__ = ["is_judge_error"]
