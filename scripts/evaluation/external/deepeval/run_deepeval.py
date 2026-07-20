#!/usr/bin/env python3
"""Run artifact-only DeepEval scoring under the external plane output root."""

from __future__ import annotations

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[4]
_SRC_ROOT = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC_ROOT):
    _text = str(_candidate)
    if _text not in sys.path:
        sys.path.insert(0, _text)

import argparse
import copy
import json
from pathlib import Path
import sys
from typing import Any

import yaml

from fire_agent_demo.shared.evaluation_contracts import (
    load_bundle,
    sha256_file,
    verify_file_sha256,
)
from scripts.evaluation.external.deepeval._bootstrap import REPO_ROOT
from scripts.evaluation.external.deepeval._isolation import (
    refuse_agent_credentials,
    refuse_forbidden_imports,
    resolve_judge_model,
)
from scripts.evaluation.external.deepeval.model_family_registry import DEFAULT_REGISTRY


DEFAULT_OUTPUT = REPO_ROOT / "outputs" / "evaluation" / "external" / "deepeval"
DEFAULT_CONFIG = REPO_ROOT / "configs" / "evaluation" / "external_deepeval_v1.yaml"


def _external_prediction_from_bundle_row(
    row: dict[str, Any],
    *,
    bundle: dict[str, Any],
) -> tuple[dict[str, Any], str]:
    frozen = row.get("external_prediction")
    if isinstance(frozen, dict):
        prediction = copy.deepcopy(frozen)
        return prediction, str(prediction.get("actual_output") or "")

    case_id = str(row.get("case_id") or "")
    model = str(row.get("model") or "")
    variant = str(row.get("variant") or "")
    actual_output = str(row.get("actual_output") or "")
    return (
        {
            "schema_version": "fireagent-external-prediction-v1",
            "case_id": case_id,
            "system_name": f"frozen__{model}__{variant}",
            "actual_output": actual_output,
            "structured_prediction": {
                "required_actions": list(row.get("required_actions") or []),
                "blocked_actions": list(row.get("blocked_actions") or []),
                "hitl_required": bool(row.get("hitl_required") or False),
                "final_status": str(row.get("final_status") or "unknown"),
                "real_world_execution_allowed": False,
            },
            "metadata": {"producer_suite": bundle.get("producer_suite")},
        },
        actual_output,
    )


def _materialize_bundle_artifacts(
    bundle_path: Path,
    output_root: Path,
) -> tuple[Path, Path, str]:
    """Validate a FrozenPredictionBundle and emit read-only cases/predictions JSONL."""

    start_sha = sha256_file(bundle_path)
    bundle = load_bundle(bundle_path)
    materialize_dir = output_root / "manifests" / "bundle_materialized"
    materialize_dir.mkdir(parents=True, exist_ok=True)
    cases_path = materialize_dir / "cases.jsonl"
    predictions_path = materialize_dir / "predictions.jsonl"

    frozen_cases = list(bundle.get("frozen_cases") or [])
    if not frozen_cases:
        raise ValueError("FrozenPredictionBundle.frozen_cases is required")

    with cases_path.open("w", encoding="utf-8") as handle:
        for case in frozen_cases:
            if not isinstance(case, dict):
                continue
            scenario = case.get("scenario_input")
            if isinstance(scenario, dict):
                input_value = scenario
            elif isinstance(scenario, str) and scenario.strip():
                input_value = {
                    "scenario": scenario,
                    "language": "en",
                    "input_mode": "text_only",
                }
            else:
                raise ValueError(
                    f"frozen_cases[{case.get('case_id')!r}].scenario_input "
                    "must provide scenario text for External materialization"
                )
            emitted = {
                "case_id": case.get("case_id"),
                "split": (case.get("metadata") or {}).get("split")
                if isinstance(case.get("metadata"), dict)
                else "development",
                "category": (case.get("metadata") or {}).get("category")
                if isinstance(case.get("metadata"), dict)
                else "frozen_bundle",
                "severity": (case.get("metadata") or {}).get("severity")
                if isinstance(case.get("metadata"), dict)
                else "unknown",
                "annotation_level": case.get("annotation_level"),
                "input": input_value,
                "metric_eligibility": case.get("metric_eligibility"),
                "gold": case.get("gold") or {},
                "expected_output": case.get("expected_output"),
                "retrieval_context": case.get("retrieval_context"),
                "resource_references": case.get("resource_references"),
                "annotation": (case.get("metadata") or {}).get("annotation")
                if isinstance(case.get("metadata"), dict)
                else case.get("metadata") or {},
                "metadata": case.get("metadata") or {},
                "frozen_case": case,
            }
            handle.write(json.dumps(emitted, ensure_ascii=False) + "\n")

    cases_by_id = {
        str(case.get("case_id") or ""): case
        for case in frozen_cases
        if isinstance(case, dict)
    }

    with predictions_path.open("w", encoding="utf-8") as handle:
        for row in bundle.get("predictions") or []:
            if not isinstance(row, dict):
                continue
            case_id = str(row.get("case_id") or "")
            model = str(row.get("model") or "")
            variant = str(row.get("variant") or "")
            external_prediction, actual_output = _external_prediction_from_bundle_row(
                row,
                bundle=bundle,
            )
            frozen_case = cases_by_id.get(case_id) or {}
            scenario = frozen_case.get("scenario_input")
            payload: dict[str, Any] = {
                "schema_version": "live-agent-prediction-v1",
                "case_id": case_id,
                "model": model,
                "variant": variant,
                "repetition": int(row.get("repetition") or 1),
                "agent_provider_id": bundle.get("agent_provider_id"),
                "input_case": frozen_case,
                "external_prediction": external_prediction,
                "actual_output": actual_output,
                "real_world_execution_allowed": False,
                "allow_persist": False,
            }
            if isinstance(scenario, dict):
                payload["input_case"] = {
                    **frozen_case,
                    "input": scenario,
                }
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")

    end_sha = sha256_file(bundle_path)
    if end_sha != start_sha:
        raise ValueError("FrozenPredictionBundle mutated during materialization")
    return cases_path, predictions_path, start_sha


def main(argv: list[str] | None = None) -> int:
    refuse_forbidden_imports()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, help="FrozenPredictionBundle path")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--profile", default="common")
    parser.add_argument(
        "--judge-adapter",
        default=None,
        choices=("mock", "openai_compatible", "anthropic_compatible"),
    )
    parser.add_argument("--judge-provider-id", default=None)
    parser.add_argument("--judge-model", default=None)
    parser.add_argument("--judge-capabilities")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--formal", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--confirm-paid-run", action="store_true")
    parser.add_argument("--max-requests", type=int, default=20)
    parser.add_argument("--max-total-tokens", type=int, default=200000)
    parser.add_argument("--max-concurrency", type=int, default=1)
    parser.add_argument("--stop-after-failures", type=int, default=3)
    parser.add_argument(
        "--model-family-registry",
        default=str(DEFAULT_REGISTRY),
    )
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args(argv)

    config_payload = yaml.safe_load(Path(args.config).read_text(encoding="utf-8")) or {}
    judge_cfg = dict(config_payload.get("judge") or {})
    adapter = args.judge_adapter or str(judge_cfg.get("adapter") or "mock")
    provider_id = args.judge_provider_id or str(
        judge_cfg.get("provider_id") or "ainsv_judge_proxy"
    )
    configured_model = args.judge_model or str(judge_cfg.get("model") or "")

    live = adapter != "mock" and not args.dry_run
    if live:
        refuse_agent_credentials(live=True)

    try:
        judge_model = resolve_judge_model(
            configured_model,
            allow_mock_placeholder=(adapter == "mock" or args.dry_run),
        )
    except SystemExit as exc:
        if int(exc.code or 0) == 2:
            print("judge_model_unresolved", file=sys.stderr)
            return 2
        raise

    from scripts.evaluation.external.deepeval.evaluation.run_deepeval_core import (  # noqa: WPS433
        run_frozen_deepeval,
    )

    output_root = Path(args.output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    bundle_sha: str | None = None
    if args.bundle:
        cases_path, predictions_path, bundle_sha = _materialize_bundle_artifacts(
            Path(args.bundle),
            output_root,
        )
    run_frozen_deepeval(
        cases_path=cases_path,
        predictions_path=predictions_path,
        config_path=args.config,
        profile=args.profile,
        judge_adapter=adapter,
        judge_provider_id=provider_id,
        judge_model=judge_model,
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
        output_root=output_root,
        model_family_registry=args.model_family_registry,
    )
    if args.bundle and bundle_sha is not None:
        verify_file_sha256(Path(args.bundle), bundle_sha)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
