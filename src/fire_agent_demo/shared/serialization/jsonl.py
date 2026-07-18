"""JSONL helpers."""

from __future__ import annotations

from pathlib import Path


def count_jsonl(path: Path) -> int:
    if not path.is_file():
        return 0
    with path.open("r", encoding="utf-8") as file:
        return sum(1 for line in file if line.strip())


__all__ = ["count_jsonl"]
