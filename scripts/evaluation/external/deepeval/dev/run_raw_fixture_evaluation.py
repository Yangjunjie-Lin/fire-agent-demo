#!/usr/bin/env python3
"""Development/fixture-only raw-input compatibility CLI.

This non-canonical command accepts raw cases and predictions solely for local
mock fixtures. Canonical External Evaluation accepts FrozenPredictionBundle.
"""

from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[5]
for candidate in (REPO_ROOT, REPO_ROOT / "src"):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from scripts.evaluation.external.deepeval.evaluation.run_deepeval_core import run_frozen_deepeval


def main(argv: list[str] | None = None) -> int:
    warnings.warn(
        "raw cases/predictions are non-canonical fixture inputs",
        DeprecationWarning,
        stacklevel=2,
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", required=True)
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--profile", default="common")
    parser.add_argument("--judge-adapter", default="mock", choices=("mock",))
    parser.add_argument("--judge-provider-id", default="mock")
    parser.add_argument("--judge-model", default="mock-judge-v1")
    parser.add_argument(
        "--output-root",
        default=str(
            REPO_ROOT
            / "outputs"
            / "evaluation"
            / "external"
            / "deepeval"
            / "fixtures"
            / "raw"
        ),
    )
    args = parser.parse_args(argv)
    if args.judge_adapter != "mock":
        parser.error("raw fixture evaluation permits only the mock Judge")
    run_frozen_deepeval(
        cases_path=args.cases,
        predictions_path=args.predictions,
        config_path=args.config,
        profile=args.profile,
        judge_adapter="mock",
        judge_provider_id=args.judge_provider_id,
        judge_model=args.judge_model,
        dry_run=False,
        output_root=args.output_root,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

