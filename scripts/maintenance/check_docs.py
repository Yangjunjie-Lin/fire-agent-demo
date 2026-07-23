#!/usr/bin/env python3
"""Lightweight documentation hygiene check for repository maintenance."""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.maintenance.check_documentation_links import main as check_main  # noqa: E402


def main() -> int:
    return check_main()


if __name__ == "__main__":
    raise SystemExit(main())
