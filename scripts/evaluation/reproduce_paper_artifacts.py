#!/usr/bin/env python3
"""Deprecated wrapper: use scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

_TARGET = (
    Path(__file__).resolve().parent / "fireagent_bench" / "reproduce_paper_artifacts.py"
)


def main() -> None:
    print(
        "DEPRECATED: scripts/evaluation/reproduce_paper_artifacts.py has moved to "
        "scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py. "
        "Forwarding...",
        file=sys.stderr,
    )
    sys.argv[0] = str(_TARGET)
    runpy.run_path(str(_TARGET), run_name="__main__")


if __name__ == "__main__":
    main()
