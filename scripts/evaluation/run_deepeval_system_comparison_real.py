#!/usr/bin/env python3
"""CLI entry for the research-grade real paid comparison."""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fire_agent_demo.control_planes.evaluation.real_comparison_v1 import cli_main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(cli_main())
