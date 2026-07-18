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

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    LEGACY_PUBLIC_EVAL,
    LEGACY_PUBLIC_PREDICTIONS,
    TEST_PUBLIC_CASES,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.evaluator import evaluate_benchmark
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import (
    read_json,
    read_jsonl,
    write_json,
)
from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (
    add_path_root_arguments,
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)


DEFAULT_CASES = TEST_PUBLIC_CASES
DEFAULT_PREDICTIONS = LEGACY_PUBLIC_PREDICTIONS
DEFAULT_OUTPUT = LEGACY_PUBLIC_EVAL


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
    add_path_root_arguments(parser)
    args = parser.parse_args()
    output_root = resolve_output_root(args.output_root)
    artifact_root = resolve_artifact_root(args.artifact_root)
    args.predictions = remap_under_root(
        args.predictions,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    args.output = remap_under_root(
        args.output,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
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
