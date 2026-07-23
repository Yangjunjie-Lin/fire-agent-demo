#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "src"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fire_agent_demo.control_planes.evaluation.assurance_literature_v1.orchestrator import run_comparison  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build N/A-aware assurance-literature comparison artifacts.")
    parser.add_argument("--external-repo", type=Path, default=ROOT.parent / "fire-external-baseline-reproduction")
    parser.add_argument("--external-run", type=Path)
    parser.add_argument("--config", type=Path, default=ROOT / "configs/evaluation/assurance_literature_comparison_v1.yaml")
    parser.add_argument("--output-root", type=Path, default=ROOT / "artifacts/assurance_literature_comparison_v1/runs")
    parser.add_argument("--run-id")
    args = parser.parse_args(argv)
    run_dir = run_comparison(
        repo_root=ROOT,
        external_repo=args.external_repo.resolve(),
        config_path=args.config.resolve(),
        output_root=args.output_root.resolve(),
        run_id=args.run_id,
        external_run=args.external_run.resolve() if args.external_run else None,
    )
    print(run_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

