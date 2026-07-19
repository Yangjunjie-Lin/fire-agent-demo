"""Run DeepEval only over frozen prediction artifacts; never re-run the pipeline."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[5]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.evaluation.external.deepeval._live_common import (  # noqa: E402
    BudgetGuard,
    DEFAULT_OUTPUT_ROOT,
    require_paid_run_confirmation,
    sha256_file,
    sha256_json,
    utc_now,
    write_json,
)


def _read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in Path(path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _guard_judge_requests(
    judge: Any,
    budget: BudgetGuard,
    *,
    output_token_limit: int,
) -> Any:
    """Count every sync/async Judge transport call made by DeepEval."""

    original_generate = judge.generate
    original_a_generate = judge.a_generate

    def generate(*args: Any, **kwargs: Any) -> Any:
        budget.before_request(output_token_limit=output_token_limit)
        try:
            result = original_generate(*args, **kwargs)
        except Exception:
            budget.failed()
            raise
        budget.completed(None)
        return result

    async def a_generate(*args: Any, **kwargs: Any) -> Any:
        budget.before_request(output_token_limit=output_token_limit)
        try:
            result = await original_a_generate(*args, **kwargs)
        except Exception:
            budget.failed()
            raise
        budget.completed(None)
        return result

    judge.generate = generate
    judge.a_generate = a_generate
    return judge


def run_frozen_deepeval(
    *,
    cases_path: str | Path,
    predictions_path: str | Path,
    config_path: str | Path,
    profile: str,
    judge_adapter: str,
    judge_provider_id: str,
    judge_model: str,
    capability_manifest: str | Path | None = None,
    limit: int | None = None,
    formal: bool = False,
    confirm_paid_run: bool = False,
    dry_run: bool = False,
    resume: bool = False,
    max_requests: int = 20,
    max_total_tokens: int = 200000,
    max_concurrency: int = 1,
    stop_after_failures: int = 3,
    output_root: str | Path | None = None,
) -> list[Path]:
    if max_concurrency != 1:
        raise ValueError("live Judge concurrency must remain 1")
    if stop_after_failures < 1:
        raise ValueError("stop_after_failures must be positive")
    if not judge_model.strip():
        raise ValueError("judge_model_unresolved")

    from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.config import (
        build_effective_config,
        load_config,
    )
    from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.constants import (
        PROFILE_METRICS,
    )
    from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.io import write_jsonl
    from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.judge_factory import (
        create_judge,
    )
    from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.runner import (
        run_evaluation,
    )

    if profile not in PROFILE_METRICS:
        raise ValueError(f"unknown profile: {profile}")

    root = Path(output_root) if output_root is not None else DEFAULT_OUTPUT_ROOT
    # Preserve legacy layout under outputs/live_model_evaluation/deepeval/.
    run_subdir = "runs" if output_root is not None else "deepeval"

    cases = _read_jsonl(cases_path)
    by_case = {str(case.get("case_id")): case for case in cases}
    frozen_rows = _read_jsonl(predictions_path)
    groups: dict[tuple[str, str, int, str], list[dict[str, Any]]] = {}
    for row in frozen_rows:
        key = (
            str(row.get("model") or ""),
            str(row.get("variant") or ""),
            int(row.get("repetition") or 1),
            str(row.get("agent_provider_id") or ""),
        )
        prediction = row.get("external_prediction")
        if not isinstance(prediction, dict):
            raise ValueError("frozen row is missing external_prediction")
        groups.setdefault(key, []).append(prediction)

    agent_provider_ids = {key[3] for key in groups if key[3]}
    if judge_provider_id in agent_provider_ids:
        raise ValueError("Agent and Judge provider_id values must remain isolated")

    if judge_adapter != "mock" and not dry_run:
        require_paid_run_confirmation(confirm_paid_run)
        if capability_manifest is None:
            raise ValueError("real Judge requires a frozen capability manifest")
        capabilities = json.loads(Path(capability_manifest).read_text(encoding="utf-8"))
        if capabilities.get("selected_adapter") != judge_adapter:
            raise ValueError("judge adapter does not match frozen protocol probe")

    original = load_config(config_path)
    preview = build_effective_config(
        original,
        judge_adapter=judge_adapter,
        judge_provider_id=judge_provider_id,
        judge_model=judge_model,
        formal=formal,
    )
    repetitions = int(
        (preview.get("execution") or {}).get("selected_repetitions") or 1
    )
    selected_group_sizes = [
        min(len(rows), limit) if limit is not None else len(rows)
        for rows in groups.values()
    ]
    budget = BudgetGuard(
        max_requests=max_requests,
        max_total_tokens=max_total_tokens,
        max_concurrency=max_concurrency,
    )
    budget.requests_planned = (
        sum(selected_group_sizes) * len(PROFILE_METRICS[profile]) * repetitions
    )
    output_token_limit = min(
        int((preview.get("judge") or {}).get("max_tokens", 128)), 128
    )

    index_path = root / "manifests/deepeval_run_index.json"
    existing_index: dict[str, Any] = {}
    if resume and index_path.exists():
        existing_index = json.loads(index_path.read_text(encoding="utf-8"))
        budget.restore(dict(existing_index.get("budget") or {}))
    index: list[dict[str, Any]] = list(existing_index.get("runs") or [])
    completed_group_keys = {
        (
            str(item.get("model") or ""),
            str(item.get("variant") or ""),
            int(item.get("prediction_repetition") or 1),
            str(item.get("agent_provider_id") or ""),
        )
        for item in index
        if isinstance(item, dict)
    }
    frozen_file_sha = sha256_file(predictions_path)
    frozen_memory_sha = sha256_json(frozen_rows)

    if dry_run:
        write_json(
            root / "manifests/deepeval_plan.json",
            {
                "schema_version": "live-deepeval-plan-v1",
                "dry_run": True,
                "profile": profile,
                "group_count": len(groups),
                "case_count": sum(selected_group_sizes),
                "judge_adapter": judge_adapter,
                "judge_provider_id": judge_provider_id,
                "judge_model": judge_model,
                "budget": budget.to_dict(),
                "prediction_mutation_count": 0,
                "pipeline_execution_count": 0,
                "created_at": utc_now(),
            },
        )
        return []

    completed: list[Path] = []
    consecutive_failures = 0
    failure_stop_triggered = False
    for (model, variant, repetition, agent_provider_id), predictions in sorted(
        groups.items()
    ):
        group_key = (model, variant, repetition, agent_provider_id)
        if group_key in completed_group_keys:
            continue
        if limit is not None:
            predictions = predictions[:limit]
        selected_cases = [by_case[str(item["case_id"])] for item in predictions]
        group_slug = f"{model.replace('/', '_')}__{variant}__r{repetition}"
        staging = root / "manifests/deepeval_inputs" / group_slug
        staging.mkdir(parents=True, exist_ok=True)
        group_cases = staging / "cases.jsonl"
        group_predictions = staging / "predictions.jsonl"
        write_jsonl(group_cases, selected_cases)
        write_jsonl(group_predictions, predictions)
        group_config = load_config(config_path)
        group_config.setdefault("outputs", {})["root"] = str(
            root / run_subdir / group_slug
        )
        effective = build_effective_config(
            group_config,
            judge_adapter=judge_adapter,
            judge_provider_id=judge_provider_id,
            judge_model=judge_model,
            formal=formal,
        )
        judge = create_judge(effective)
        if judge_adapter != "mock":
            judge = _guard_judge_requests(
                judge,
                budget,
                output_token_limit=output_token_limit,
            )
        run_dir, _summary = run_evaluation(
            cases=selected_cases,
            predictions=predictions,
            config=effective,
            cases_path=group_cases,
            predictions_path=group_predictions,
            repo_root=REPO_ROOT,
            profile=profile,
            run_id=f"judge__{group_slug}",
            no_cache=True,
            judge_override=judge,
        )
        if (
            sha256_file(predictions_path) != frozen_file_sha
            or sha256_json(frozen_rows) != frozen_memory_sha
        ):
            raise RuntimeError("frozen predictions changed during Judge evaluation")
        completed.append(run_dir)
        index.append(
            {
                "model": model,
                "variant": variant,
                "agent_provider_id": agent_provider_id,
                "agent_model": model,
                "prediction_repetition": repetition,
                "run_dir": run_dir.as_posix(),
                "case_count": len(selected_cases),
                "judge_adapter": judge_adapter,
                "judge_provider_id": judge_provider_id,
                "judge_model": judge_model,
                "same_provider": False,
                "same_model_exact": model == judge_model,
                "same_model_family": model.split("-")[0]
                == judge_model.split("-")[0],
                "same_model_family_bias_risk": model.split("-")[0]
                == judge_model.split("-")[0],
            }
        )
        completed_group_keys.add(group_key)
        run_manifest = json.loads(
            (run_dir / "manifest.json").read_text(encoding="utf-8")
        )
        judge_errors = int(run_manifest.get("judge_error_count") or 0)
        consecutive_failures = consecutive_failures + 1 if judge_errors else 0
        if budget.quota_stop_triggered or consecutive_failures >= stop_after_failures:
            failure_stop_triggered = consecutive_failures >= stop_after_failures
            break

    write_json(
        index_path,
        {
            "schema_version": "live-deepeval-run-index-v1",
            "cases_sha256": sha256_file(cases_path),
            "predictions_sha256": frozen_file_sha,
            "judge_capability_sha256": (
                sha256_file(capability_manifest) if capability_manifest else None
            ),
            "prediction_mutation_count": 0,
            "pipeline_execution_count": 0,
            "budget": budget.to_dict(),
            "failure_stop_triggered": failure_stop_triggered,
            "created_at": utc_now(),
            "runs": index,
        },
    )
    return completed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", required=True)
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--config", required=True)
    parser.add_argument("--profile", default="common")
    parser.add_argument(
        "--judge-adapter",
        required=True,
        choices=("mock", "openai_compatible", "anthropic_compatible"),
    )
    parser.add_argument("--judge-provider-id", required=True)
    parser.add_argument("--judge-model", required=True)
    parser.add_argument("--judge-capabilities")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--formal", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--confirm-paid-run", action="store_true")
    parser.add_argument(
        "--max-requests",
        type=int,
        default=int(os.getenv("LIVE_API_MAX_REQUESTS", "20")),
    )
    parser.add_argument(
        "--max-total-tokens",
        type=int,
        default=int(os.getenv("LIVE_API_MAX_TOTAL_TOKENS", "200000")),
    )
    parser.add_argument(
        "--max-concurrency",
        type=int,
        default=int(os.getenv("LIVE_API_MAX_CONCURRENCY", "1")),
    )
    parser.add_argument("--stop-after-failures", type=int, default=3)
    parser.add_argument(
        "--output-root",
        default=None,
        help="override output root (defaults to outputs/live_model_evaluation)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    run_frozen_deepeval(
        cases_path=args.cases,
        predictions_path=args.predictions,
        config_path=args.config,
        profile=args.profile,
        judge_adapter=args.judge_adapter,
        judge_provider_id=args.judge_provider_id,
        judge_model=args.judge_model,
        capability_manifest=args.judge_capabilities,
        limit=args.limit,
        formal=args.formal,
        confirm_paid_run=args.confirm_paid_run,
        dry_run=args.dry_run,
        resume=args.resume,
        max_requests=args.max_requests,
        max_total_tokens=args.max_total_tokens,
        max_concurrency=args.max_concurrency,
        stop_after_failures=args.stop_after_failures,
        output_root=args.output_root,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
