from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.evaluation.fireagent_bench.core.artifact_paths import (
    LEGACY_INTERNAL_AGGREGATE_EVAL,
    LEGACY_PUBLIC_EVAL,
    PAPER_STYLE_REPORT,
    SEED_CURATED_EVAL,
    SEED_CURATED_EVIDENCE_VALIDATION,
    SEED_CURATED_PREDICTIONS,
)
from fire_agent_demo.evaluation.fireagent_bench.reporting.paper_report import build_paper_style_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Build paper-style benchmark report.")
    parser.add_argument("--legacy-eval", type=Path, default=LEGACY_PUBLIC_EVAL)
    parser.add_argument("--seed-eval", type=Path, default=SEED_CURATED_EVAL)
    parser.add_argument(
        "--seed-predictions",
        type=Path,
        default=SEED_CURATED_PREDICTIONS,
    )
    parser.add_argument(
        "--seed-evidence-validation",
        type=Path,
        default=SEED_CURATED_EVIDENCE_VALIDATION,
    )
    parser.add_argument(
        "--legacy-internal-aggregate-eval",
        type=Path,
        default=LEGACY_INTERNAL_AGGREGATE_EVAL,
        help="legacy_internal_aggregate evaluation JSON (not external generalization).",
    )
    parser.add_argument(
        "--external-eval",
        type=Path,
        default=None,
        help="Deprecated alias for --legacy-internal-aggregate-eval.",
    )
    parser.add_argument("--output", type=Path, default=PAPER_STYLE_REPORT)
    args = parser.parse_args()
    aggregate_eval = args.external_eval or args.legacy_internal_aggregate_eval
    try:
        build_paper_style_report(
            legacy_evaluation_path=args.legacy_eval,
            seed_evaluation_path=args.seed_eval,
            seed_predictions_path=args.seed_predictions,
            seed_evidence_validation_path=args.seed_evidence_validation,
            legacy_internal_aggregate_evaluation_path=aggregate_eval,
            output_path=args.output,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print(f"Wrote paper-style report: {args.output}")


if __name__ == "__main__":
    main()
