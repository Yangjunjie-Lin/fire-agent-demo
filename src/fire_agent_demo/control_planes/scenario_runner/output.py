"""CLI/stdout helpers for scenario and module runners."""

from __future__ import annotations

import json
from typing import Any


def dump_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


__all__ = ["dump_json"]
