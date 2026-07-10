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
    LEGACY_PUBLIC_PREDICTIONS,
    TEST_PUBLIC_CASES,
)
from fire_agent_demo.evaluation.fireagent_bench.core.io import read_jsonl, write_json
from fire_agent_demo.evaluation.fireagent_bench.execution.runner import (
    SUPPORTED_METHODS,
    run_benchmark,
)
from fire_agent_demo.evaluation.freeze.path_roots import (
    add_path_root_arguments,
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)


DEFAULT_CASES = TEST_PUBLIC_CASES
DEFAULT_OUTPUT = LEGACY_PUBLIC_PREDICTIONS


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FireAgent-Bench v1.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--method", choices=SUPPORTED_METHODS, default="full_system")
    parser.add_argument("--llm-mode", choices=("mock", "off", "api"), default="mock")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--max-cases", type=int)
    add_path_root_arguments(parser)
    args = parser.parse_args()
    output_root = resolve_output_root(args.output_root)
    artifact_root = resolve_artifact_root(args.artifact_root)
    args.output = remap_under_root(
        args.output,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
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
