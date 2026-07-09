from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.evaluation.fireagent_bench.evaluator import evaluate_benchmark
from fire_agent_demo.evaluation.fireagent_bench.io import (
    read_json,
    read_jsonl,
    write_json,
)


DEFAULT_CASES = (
    REPO_ROOT / "tests" / "evaluation" / "fireagent_bench" / "cases"
    / "fireagent_bench_test_public.jsonl"
)
DEFAULT_PREDICTIONS = (
    REPO_ROOT / "tests" / "evaluation" / "fireagent_bench" / "results"
    / "full_system_mock_predictions.json"
)
DEFAULT_OUTPUT = DEFAULT_PREDICTIONS.with_name("full_system_mock.json")


def _predictions(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict) and isinstance(payload.get("predictions"), list):
        return [item for item in payload["predictions"] if isinstance(item, dict)]
    raise ValueError("predictions file must be an array or contain a predictions array")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate FireAgent-Bench traces.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--predictions", type=Path, default=DEFAULT_PREDICTIONS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    result = evaluate_benchmark(
        read_jsonl(args.cases),
        _predictions(read_json(args.predictions)),
    )
    write_json(args.output, result)
    summary = result["metric_summary"]
    print(
        "FireAgent-Bench evaluation: "
        f"cases={result['case_count']} "
        f"score={summary['safety_gated_overall_score']:.4f} "
        f"critical_failure_rate={summary['critical_failure_rate']:.4f} "
        f"output={args.output}"
    )


if __name__ == "__main__":
    main()
