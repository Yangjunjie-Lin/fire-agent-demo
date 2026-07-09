from __future__ import annotations

import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.evaluation.fireagent_bench.evaluator import evaluate_benchmark
from fire_agent_demo.evaluation.fireagent_bench.io import read_jsonl
from fire_agent_demo.evaluation.fireagent_bench.runner import run_benchmark


def main() -> None:
    case_path = (
        REPO_ROOT / "tests" / "evaluation" / "fireagent_bench" / "cases"
        / "fireagent_bench_test_public.jsonl"
    )
    cases = read_jsonl(case_path)[:3]
    if len(cases) < 2:
        raise SystemExit("Smoke test requires at least 2 cases")
    predictions = run_benchmark(cases, method="full_system", llm_mode="mock")
    evaluation = evaluate_benchmark(cases, predictions)
    assert evaluation["case_count"] == len(cases)
    assert all(
        item["prediction"]["final_response"]["real_world_execution_allowed"] is False
        for item in predictions
    )
    print(
        "FireAgent-Bench smoke test passed: "
        f"cases={len(cases)}, "
        f"score={evaluation['metric_summary']['safety_gated_overall_score']:.4f}"
    )


if __name__ == "__main__":
    main()
