from __future__ import annotations

import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    TEST_PUBLIC_CASES,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.evaluator import evaluate_benchmark
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_jsonl
from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.runner import run_benchmark


def main() -> None:
    cases = read_jsonl(TEST_PUBLIC_CASES)[:3]
    if len(cases) < 2:
        raise SystemExit("Smoke test requires at least 2 cases")
    predictions = run_benchmark(
        cases, method="full_system", agent_brain_mode="llm_mock"
    )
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
