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
    LEGACY_PUBLIC_RESULTS_DIR,
    PAPER_TABLES_DIR,
    TEST_PUBLIC_CASES,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.evaluator import evaluate_benchmark
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_json, read_jsonl, write_json
from fire_agent_demo.control_planes.evaluation.fireagent_bench.execution.runner import (
    SUPPORTED_METHODS,
    run_methods,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.methods.causal_ablations import is_causal_method
from fire_agent_demo.control_planes.evaluation.fireagent_bench.reporting.result_registry import attach_causal_reference
from fire_agent_demo.control_planes.evaluation.fireagent_bench.reporting.tables import write_table_artifacts
from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (
    add_path_root_arguments,
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)


DEFAULT_CASES = TEST_PUBLIC_CASES
DEFAULT_RESULTS = LEGACY_PUBLIC_RESULTS_DIR
DEFAULT_REPORTS = PAPER_TABLES_DIR


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare FireAgent-Bench methods.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument(
        "--agent-brain-mode",
        choices=("deterministic", "llm_mock", "llm_api"),
        default="llm_mock",
    )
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
    add_path_root_arguments(parser)
    args = parser.parse_args()
    output_root = resolve_output_root(args.output_root)
    artifact_root = resolve_artifact_root(args.artifact_root)
    args.output_dir = remap_under_root(
        args.output_dir,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    ).resolve()
    args.reports_dir = remap_under_root(
        args.reports_dir,
        kind="artifact",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    ).resolve()
    args.cases = args.cases.resolve()
    methods = args.methods or list(SUPPORTED_METHODS)
    if "full_system" in methods:
        methods = ["full_system"] + [m for m in methods if m != "full_system"]
    cases = read_jsonl(args.cases)
    if args.max_cases is not None:
        cases = cases[: max(args.max_cases, 0)]
    predictions = run_methods(
        cases, methods=methods, agent_brain_mode=args.agent_brain_mode
    )
    pending: list[tuple[str, dict, Path, Path | None]] = []
    full_ref_eval: Path | None = None
    full_ref_pred: Path | None = None
    for method in methods:
        prediction_path = args.output_dir / f"{method}_{args.agent_brain_mode}_predictions.json"
        evaluation_path = args.output_dir / f"{method}_{args.agent_brain_mode}.json"
        if args.save_predictions or method == "full_system":
            write_json(
                prediction_path,
                {
                    "benchmark": "FireAgent-Bench v1",
                    "method": method,
                    "agent_brain_mode": args.agent_brain_mode,
                    "predictions": predictions[method],
                },
            )
        result = evaluate_benchmark(cases, predictions[method])
        if method == "full_system":
            full_ref_eval = evaluation_path
            full_ref_pred = prediction_path if prediction_path.is_file() else None
            write_json(evaluation_path, result)
        else:
            pending.append((method, result, evaluation_path, full_ref_pred))
    evaluations: list[dict] = []
    if full_ref_eval is not None and full_ref_eval.is_file():
        full_result = read_json(full_ref_eval)
        evaluations.append(full_result)
    for method, result, evaluation_path, ref_pred in pending:
        if is_causal_method(method) and full_ref_eval is not None and full_ref_eval.is_file():
            result = attach_causal_reference(
                result,
                reference_eval_path=full_ref_eval,
                reference_pred_path=ref_pred,
                split=args.cases.stem,
            )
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
