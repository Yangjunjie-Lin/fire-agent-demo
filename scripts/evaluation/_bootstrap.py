"""Shared evaluation script bootstrap for local invocations.

Prefer `PYTHONPATH=src` / `python -m` in CI. This module exists for Windows and
ad-hoc script entrypoints that still need a single controlled path insert.
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SRC = _REPO_ROOT / "src"


def ensure_src_on_path() -> Path:
    """Insert ``src`` once onto ``sys.path`` and return the repo root."""

    src = str(_SRC)
    if src not in sys.path:
        sys.path.insert(0, src)
    return _REPO_ROOT


REPO_ROOT = ensure_src_on_path()
SRC_ROOT = _SRC

__all__ = ["REPO_ROOT", "SRC_ROOT", "ensure_src_on_path"]
