"""Make repository root and ``src`` importable for internal evaluation scripts."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_ROOT = REPO_ROOT / "src"

for candidate in (REPO_ROOT, SRC_ROOT):
    text = str(candidate)
    if text not in sys.path:
        sys.path.insert(0, text)

__all__ = ["REPO_ROOT", "SRC_ROOT"]
