from __future__ import annotations

import argparse
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.control_planes.evaluation.resource_experiments.config import load_experiment_config
from fire_agent_demo.control_planes.evaluation.resource_experiments.formal_gate import (
    FormalExperimentBlockedError,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.resume_integrity import (
    ResumeIntegrityError,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.runner import (
    ResourceMutationDetectedError,
    run_resource_experiment,
)

DEFAULT_CONFIG = REPO_ROOT / "configs" / "experiments" / "resource_benchmark_v1.yaml"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Large-scale Resource Experiment Runner "
            "(offline-safe defaults: workers=1, LLM off)."
        )
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help="Experiment YAML (default: configs/experiments/resource_benchmark_v1.yaml)",
    )
    parser.add_argument("--workers", type=int, default=None)
    parser.add_argument("--shard-count", type=int, default=None)
    parser.add_argument("--shard-index", type=int, default=None)
    parser.add_argument(
        "--resume",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Resume from existing run_state when --run-id is set.",
    )
    parser.add_argument("--max-cases", type=int, default=None)
    parser.add_argument("--output-root", type=Path, default=None)
    parser.add_argument(
        "--allow-api-concurrency",
        action="store_true",
        help="Allow workers>1 when agent_brain_mode is llm_api.",
    )
    parser.add_argument(
        "--run-id",
        default=None,
        help="Optional run id (required with --resume to continue a prior run).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        experiment = load_experiment_config(
            args.config,
            workers=args.workers,
            shard_count=args.shard_count,
            shard_index=args.shard_index,
            resume=args.resume,
            max_cases=args.max_cases,
            output_root=args.output_root,
            allow_api_concurrency=bool(args.allow_api_concurrency),
        )
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: config/preflight blocked: {exc}", file=sys.stderr)
        return 2

    resume_dir = None
    if args.run_id and experiment.resume:
        candidate = experiment.output_root / experiment.experiment_id / str(args.run_id)
        # Only resume when a prior run_state exists; otherwise treat --run-id as a fresh id.
        if (candidate / "run_state.json").is_file():
            resume_dir = candidate
            # Reject resume of mutation-failed runs.
            mutation_report = candidate / "resource_mutation_report.json"
            if mutation_report.is_file():
                print(
                    "ERROR: resume blocked: prior run detected resource mutation",
                    file=sys.stderr,
                )
                return 4

    try:
        result = run_resource_experiment(
            experiment,
            run_id=args.run_id,
            resume_run_dir=resume_dir,
        )
    except FormalExperimentBlockedError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        for reason in exc.result.reasons:
            print(f"- {reason}", file=sys.stderr)
        return 2
    except ResumeIntegrityError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 4
    except ResourceMutationDetectedError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 4
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: experiment execution failed: {exc}", file=sys.stderr)
        return 3

    status = result.get("experiment_status") or "completed"
    print(
        f"Resource experiment {status}: {result['case_count']} cases -> {result['run_dir']}"
    )
    print(
        f"formal_cases={result['formal_case_count']} "
        f"resource_reload_count={result['resource_reload_count']} "
        f"execution_class={result.get('execution_class')} "
        f"formal_mode={result.get('formal_mode')} "
        f"formal_eligible={result.get('formal_eligible')}"
    )
    if status == "failed":
        return 3
    if status == "completed_with_failures":
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
