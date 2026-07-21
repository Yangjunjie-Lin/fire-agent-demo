#!/usr/bin/env python3
"""Build an immutable external-baseline/module-replacement comparison run."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC = REPO_ROOT / "src"
for value in (REPO_ROOT, SRC):
    if str(value) not in sys.path:
        sys.path.insert(0, str(value))

from fire_agent_demo.control_planes.evaluation.module_baseline_v1.orchestrator import (  # noqa: E402
    run_comparison,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--external-repo",
        type=Path,
        default=REPO_ROOT.parent / "fire-external-baseline-reproduction",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "configs/evaluation/module_baseline_comparison_v1.yaml",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=REPO_ROOT / "artifacts/module_baseline_comparison_v1/runs",
    )
    parser.add_argument("--run-id")
    parser.add_argument("--skip-dap", action="store_true")
    args = parser.parse_args()
    run_dir = run_comparison(
        repo_root=REPO_ROOT,
        external_repo=args.external_repo.resolve(),
        config_path=args.config.resolve(),
        output_root=args.output_root.resolve(),
        run_id=args.run_id,
        run_dap=not args.skip_dap,
    )
    print(run_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
