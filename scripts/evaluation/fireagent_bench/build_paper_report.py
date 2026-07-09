from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.evaluation.fireagent_bench.paper_report import build_paper_style_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Build paper-style benchmark report.")
    parser.add_argument(
        "--legacy-eval",
        type=Path,
        default=REPO_ROOT
        / "tests/evaluation/fireagent_bench/results/full_system_mock.json",
    )
    parser.add_argument(
        "--seed-eval",
        type=Path,
        default=REPO_ROOT
        / "tests/evaluation/fireagent_bench/results/full_system_seed_curated_mock.json",
    )
    parser.add_argument(
        "--seed-predictions",
        type=Path,
        default=REPO_ROOT
        / "tests/evaluation/fireagent_bench/results/full_system_seed_curated_mock_predictions.json",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT
        / "tests/evaluation/fireagent_bench/reports/fireagent_bench_paper_style_report.md",
    )
    args = parser.parse_args()
    build_paper_style_report(
        legacy_evaluation_path=args.legacy_eval,
        seed_evaluation_path=args.seed_eval,
        seed_predictions_path=args.seed_predictions,
        output_path=args.output,
    )
    print(f"Wrote paper-style report: {args.output}")


if __name__ == "__main__":
    main()
