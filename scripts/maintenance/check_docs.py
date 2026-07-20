#!/usr/bin/env python3
"""Lightweight documentation hygiene check for repository maintenance."""

from __future__ import annotations

from scripts.maintenance.check_documentation_links import main as check_main


def main() -> int:
    return check_main()


if __name__ == "__main__":
    raise SystemExit(main())
