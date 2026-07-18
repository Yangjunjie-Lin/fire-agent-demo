#!/usr/bin/env python3
"""Build a fairness-gated comparison from completed external-evaluation runs."""

from __future__ import annotations

import argparse
from pathlib import Path

from _bootstrap import REPO_ROOT  # noqa: F401

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.comparison import build_comparison


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    summary = build_comparison(args.runs, args.output)
    print(
        f"Comparison valid={summary['comparison_valid']} systems={len(summary['systems'])} "
        f"output={args.output}"
    )
    return 0 if summary["comparison_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
