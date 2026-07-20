from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    LEGACY_PUBLIC_PREDICTIONS,
    TEST_PUBLIC_CASES,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_jsonl, write_json
from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.runner import (
    SUPPORTED_METHODS,
    run_benchmark,
)
from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (
    add_path_root_arguments,
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)
from fire_agent_demo.shared.config import load_runtime_config
from fire_agent_demo.shared.resources import load_resource_bundle


DEFAULT_CASES = TEST_PUBLIC_CASES
DEFAULT_OUTPUT = LEGACY_PUBLIC_PREDICTIONS
DEFAULT_RESOURCE_CONFIG = REPO_ROOT / "configs" / "resources" / "default_v1.yaml"
DEFAULT_RUNTIME_CONFIG = REPO_ROOT / "configs" / "runtime" / "default_v1.yaml"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run FireAgent-Bench v1.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--method", choices=SUPPORTED_METHODS, default="full_system")
    parser.add_argument(
        "--agent-brain-mode",
        choices=("deterministic", "llm_mock", "llm_api"),
        default="llm_mock",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--max-cases", type=int)
    parser.add_argument(
        "--resource-config",
        type=Path,
        default=DEFAULT_RESOURCE_CONFIG,
        help="Resource bundle YAML (default: configs/resources/default_v1.yaml)",
    )
    parser.add_argument(
        "--runtime-config",
        type=Path,
        default=DEFAULT_RUNTIME_CONFIG,
        help="Runtime config YAML (default: configs/runtime/default_v1.yaml)",
    )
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
    resource_bundle = load_resource_bundle(args.resource_config)
    runtime_config = load_runtime_config(args.runtime_config)
    predictions = run_benchmark(
        cases,
        method=args.method,
        agent_brain_mode=args.agent_brain_mode,
        resource_bundle=resource_bundle,
        runtime_config=runtime_config,
    )
    payload = {
        "benchmark": "FireAgent-Bench v1",
        "method": args.method,
        "agent_brain_mode": args.agent_brain_mode,
        "case_source": str(args.cases),
        "resource_config": str(args.resource_config),
        "runtime_config": str(args.runtime_config),
        "predictions": predictions,
    }
    write_json(args.output, payload)
    print(
        f"FireAgent-Bench: wrote {len(predictions)} {args.method} predictions "
        f"to {args.output}"
    )


if __name__ == "__main__":
    main()
