from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.evaluation.fireagent_bench.io import read_jsonl, write_json
from fire_agent_demo.evaluation.fireagent_bench.runner import (
    SUPPORTED_METHODS,
    run_benchmark,
)


DEFAULT_CASES = (
    REPO_ROOT / "tests" / "evaluation" / "fireagent_bench" / "cases"
    / "fireagent_bench_test_public.jsonl"
)
DEFAULT_OUTPUT = (
    REPO_ROOT / "tests" / "evaluation" / "fireagent_bench" / "results"
    / "full_system_mock_predictions.json"
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FireAgent-Bench v1.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--method", choices=SUPPORTED_METHODS, default="full_system")
    parser.add_argument("--llm-mode", choices=("mock", "off", "api"), default="mock")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--max-cases", type=int)
    args = parser.parse_args()
    cases = read_jsonl(args.cases)
    if args.max_cases is not None:
        cases = cases[: max(args.max_cases, 0)]
    predictions = run_benchmark(cases, method=args.method, llm_mode=args.llm_mode)
    payload = {
        "benchmark": "FireAgent-Bench v1",
        "method": args.method,
        "llm_mode": args.llm_mode,
        "case_source": str(args.cases),
        "predictions": predictions,
    }
    write_json(args.output, payload)
    print(
        f"FireAgent-Bench: wrote {len(predictions)} {args.method} predictions "
        f"to {args.output}"
    )


if __name__ == "__main__":
    main()
