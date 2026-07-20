#!/usr/bin/env python3
"""Single entrypoint for regenerating paper-facing evaluation artifacts.

Offline/mock-safe by default. Does not call paid APIs or real-world execution.

Usage:
  python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --config configs/experiments/paper_v1.yaml
  python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --dry-run
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.control_planes.evaluation.freeze.orchestration import FreezeOptions, run_freeze


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "configs/experiments/paper_v1.yaml",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--allow-paid-llm",
        action="store_true",
        help="Explicit opt-in; this script still does not auto-run paid APIs.",
    )
    parser.add_argument("--skip-pytest", action="store_true")
    parser.add_argument(
        "--skip-heavy",
        action="store_true",
        help="Skip seed/public/aggregate re-execution; rebuild reports from existing outputs.",
    )
    parser.add_argument(
        "--require-clean-start",
        action="store_true",
        help=(
            "Run a formal freeze: require a clean, up-to-date source tree and "
            "publish only via validated staging."
        ),
    )
    parser.add_argument(
        "--verify-deterministic",
        action="store_true",
        help="Run two full staging pipelines and verify normalized artifact equality.",
    )
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="Only run clean/dependency/path/schema/config checks; do not generate artifacts.",
    )
    parser.add_argument(
        "--model-id",
        default="mock_offline",
        help="Interop model_id (mock_offline always routes to smoke/; never formal).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    options = FreezeOptions(
        config=args.config,
        dry_run=args.dry_run,
        allow_paid_llm=args.allow_paid_llm,
        skip_pytest=args.skip_pytest,
        skip_heavy=args.skip_heavy,
        require_clean_start=args.require_clean_start,
        verify_deterministic=args.verify_deterministic,
        preflight_only=args.preflight_only,
        model_id=args.model_id,
    )
    return run_freeze(options)


if __name__ == "__main__":
    raise SystemExit(main())
