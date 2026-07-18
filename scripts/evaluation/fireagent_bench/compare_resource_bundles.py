#!/usr/bin/env python3
"""Compare two resource-bundle experiment runs (same dataset/runtime/method)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.control_planes.evaluation.resource_experiments.comparison import (
    ComparisonError,
    DEFAULT_BOOTSTRAP_SAMPLES,
    DEFAULT_SEED,
    compare_and_write,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Paired comparison of two resource experiment run directories. "
            "Requires identical dataset SHA, runtime config SHA, and method."
        )
    )
    parser.add_argument(
        "--runs",
        nargs=2,
        required=True,
        metavar=("DIR1", "DIR2"),
        help="Two resource experiment run directories to compare",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Output directory for comparison artifacts",
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--bootstrap-samples",
        type=int,
        default=DEFAULT_BOOTSTRAP_SAMPLES,
    )
    args = parser.parse_args()

    try:
        report = compare_and_write(
            args.runs,
            args.output,
            seed=args.seed,
            bootstrap_samples=args.bootstrap_samples,
        )
    except ComparisonError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(
        json.dumps(
            {
                "status": "ok",
                "case_count": report.get("case_count"),
                "output": str(args.output).replace("\\", "/"),
                "artifacts": report.get("output_paths"),
                "random_seed": report.get("random_seed"),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
