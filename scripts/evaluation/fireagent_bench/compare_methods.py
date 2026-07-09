from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.evaluation.fireagent_bench.evaluator import evaluate_benchmark
from fire_agent_demo.evaluation.fireagent_bench.io import read_jsonl, write_json
from fire_agent_demo.evaluation.fireagent_bench.runner import (
    SUPPORTED_METHODS,
    run_methods,
)
from fire_agent_demo.evaluation.fireagent_bench.tables import write_table_artifacts


DEFAULT_CASES = (
    REPO_ROOT / "tests" / "evaluation" / "fireagent_bench" / "cases"
    / "fireagent_bench_test_public.jsonl"
)
DEFAULT_RESULTS = (
    REPO_ROOT / "tests" / "evaluation" / "fireagent_bench" / "results"
)
DEFAULT_REPORTS = (
    REPO_ROOT / "tests" / "evaluation" / "fireagent_bench" / "reports" / "tables"
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare FireAgent-Bench methods.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--llm-mode", choices=("mock", "off", "api"), default="mock")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument(
        "--reports-dir",
        type=Path,
        default=DEFAULT_REPORTS,
        help="Directory for markdown table artifacts.",
    )
    parser.add_argument("--max-cases", type=int)
    parser.add_argument("--methods", nargs="+", choices=SUPPORTED_METHODS)
    parser.add_argument(
        "--save-predictions",
        action="store_true",
        help="Persist every method's full trace (large); summaries are always saved.",
    )
    args = parser.parse_args()
    methods = args.methods or list(SUPPORTED_METHODS)
    cases = read_jsonl(args.cases)
    if args.max_cases is not None:
        cases = cases[: max(args.max_cases, 0)]
    predictions = run_methods(cases, methods=methods, llm_mode=args.llm_mode)
    evaluations = []
    for method in methods:
        prediction_path = args.output_dir / f"{method}_{args.llm_mode}_predictions.json"
        evaluation_path = args.output_dir / f"{method}_{args.llm_mode}.json"
        if args.save_predictions or method == "full_system":
            write_json(
                prediction_path,
                {
                    "benchmark": "FireAgent-Bench v1",
                    "method": method,
                    "llm_mode": args.llm_mode,
                    "predictions": predictions[method],
                },
            )
        result = evaluate_benchmark(cases, predictions[method])
        evaluations.append(result)
        write_json(evaluation_path, result)
    write_table_artifacts(
        evaluations=evaluations,
        results_dir=args.output_dir,
        output_dir=args.reports_dir,
    )
    print(
        f"Compared {len(methods)} methods over {len(cases)} cases; "
        f"results={args.output_dir}"
    )


if __name__ == "__main__":
    main()
