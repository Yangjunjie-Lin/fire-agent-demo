#!/usr/bin/env python3
"""Explicitly freeze a compact external-evaluation run after quality gates."""

from __future__ import annotations

import argparse
from pathlib import Path

from _bootstrap import REPO_ROOT

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.result_freeze import freeze_run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument(
        "--artifact-root",
        type=Path,
        default=REPO_ROOT / "artifacts/deepeval_external_v1",
    )
    parser.add_argument("--max-judge-error-rate", type=float, default=0.01)
    parser.add_argument("--allow-development-freeze", action="store_true")
    args = parser.parse_args()
    receipt = freeze_run(
        args.run,
        args.artifact_root,
        max_judge_error_rate=args.max_judge_error_rate,
        allow_development_freeze=args.allow_development_freeze,
    )
    print(f"Frozen run={receipt['run_id']} files={len(receipt['frozen_files'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
