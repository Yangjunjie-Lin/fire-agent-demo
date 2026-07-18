#!/usr/bin/env python3
"""Canonical one-click scenario entrypoint for FireAgent research demos.

Supports only:
  - full_system
  - true causal re-execution methods (supported + reexecution)

Diagnostic baselines must use compare_methods.py / run_fireagent_bench.py.

Defaults: deterministic Agent Brain, no persist, inference_only unless --evaluate
on canonical cases (--dataset or --case-file).

Exit codes: 0 ok | 1 runtime | 2 CLI | 3 schema | 4 eval | 5 API unavailable
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.control_planes.scenario_runner import (  # noqa: E402
    EXIT_API,
    EXIT_CLI,
    EXIT_EVAL,
    EXIT_OK,
    EXIT_RUNTIME,
    EXIT_SCHEMA,
    parse_args,
    run_cli,
)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return run_cli(args)


if __name__ == "__main__":
    raise SystemExit(main())
