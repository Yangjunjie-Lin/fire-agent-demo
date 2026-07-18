#!/usr/bin/env python3
"""Calibrate completed Judge results against independent human labels."""

from __future__ import annotations

import argparse
from pathlib import Path

from _bootstrap import REPO_ROOT  # noqa: F401

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.calibration import calibrate


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--human-labels", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = calibrate(args.results, args.human_labels, args.output)
    print(f"Calibration pairs={report['pair_count']} output={args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
