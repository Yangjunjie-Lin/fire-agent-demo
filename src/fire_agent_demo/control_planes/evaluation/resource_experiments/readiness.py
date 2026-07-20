"""Large-scale readiness checks for resource experiments."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from datetime import datetime, timezone
from math import ceil
from pathlib import Path
from typing import Any

from fire_agent_demo.shared.config import config_fingerprint, load_runtime_config
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_jsonl
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import validate_case
from fire_agent_demo.control_planes.evaluation.freeze.preflight import behind_main_count
from fire_agent_demo.control_planes.evaluation.resource_experiments.config import (
    ExperimentConfig,
    experiment_config_sha256,
    load_experiment_config,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.formal_gate import (
    COMMON_LLM_API_KEY_ENV_VARS,
    evaluate_formal_experiment_gate,
    formal_gate_to_dict,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.registry import git_clean_at_start
from fire_agent_demo.control_planes.evaluation.resource_experiments.runner import (
    apply_resource_ablation,
    compute_effective_resource_fingerprint,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.scheduling import select_shard
from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.shared.resources import build_resource_manifest, load_resource_bundle

import importlib

_scenario_inputs = importlib.import_module(
    "fire_agent_demo.control_planes.scenario_runner.inputs"
)
online_input_only = _scenario_inputs.online_input_only
resolve_dynamic_state = _scenario_inputs.resolve_dynamic_state

DEFAULT_SAMPLE_CASES = 50


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix().replace("\\", "/")


def _error(
    errors: list[dict[str, Any]],
    *,
    check: str,
    exc: BaseException,
    fatal: bool = False,
) -> None:
    errors.append(
        {
            "check": check,
            "fatal": bool(fatal),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        }
    )


def _git_ahead_main_count(repo_root: Path = PROJECT_ROOT) -> int | None:
    for base in ("origin/main", "main"):
        try:
            out = subprocess.check_output(
                ["git", "rev-list", "--count", f"{base}..HEAD"],
                cwd=repo_root,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            return int(out.strip())
        except Exception:
            continue
    return None


def _api_status(experiment: ExperimentConfig | None) -> dict[str, Any]:
    if experiment is None:
        return {"api_mode_requested": None, "api_key_available": None}
    modes = {"agent_brain_mode": experiment.agent_brain_mode}
    api_requested = experiment.agent_brain_mode == "llm_api"
    available_keys = [
        name for name in COMMON_LLM_API_KEY_ENV_VARS if str(os.environ.get(name) or "").strip()
    ]
    return {
        **modes,
        "api_mode_requested": api_requested,
        "api_key_available": bool(available_keys),
        "api_key_env_vars_present": available_keys,
        "secrets_recorded": False,
    }


def _validate_sampled_cases(
    cases: list[dict[str, Any]],
    *,
    sample_cases: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    validated: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    for index, case in enumerate(cases[: max(int(sample_cases), 0)]):
        case_id = str(case.get("case_id") or f"index_{index}")
        try:
            validated.append(validate_case(case))
        except Exception as exc:  # noqa: BLE001
            errors.append(
                {
                    "case_id": case_id,
                    "index": index,
                    "error_type": type(exc).__name__,
                    "error_message": str(exc),
                }
            )
    return validated, errors


def _validate_dynamic_snapshots(
    cases: list[dict[str, Any]],
    *,
    experiment: ExperimentConfig,
    resource_bundle: Any,
) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    checked = 0
    resolved_sources: dict[str, int] = {}
    for case in cases:
        if not case.get("dynamic_snapshots") and not isinstance(case.get("dynamic_state"), dict):
            continue
        case_id = str(case.get("case_id") or "")
        try:
            online = online_input_only(case)
            _snapshot, source = resolve_dynamic_state(
                cli_state=None,
                row=online,
                resource_bundle=resource_bundle,
                case_id=case_id or None,
                formal_mode=experiment.formal_mode,
            )
            checked += 1
            resolved_sources[source] = resolved_sources.get(source, 0) + 1
        except Exception as exc:  # noqa: BLE001
            errors.append(
                {
                    "case_id": case_id,
                    "error_type": type(exc).__name__,
                    "error_message": str(exc),
                }
            )
    return {
        "snapshot_case_count": checked + len(errors),
        "validated_snapshot_case_count": checked,
        "resolved_sources": resolved_sources,
        "errors": errors,
        "ok": not errors,
    }


def check_large_scale_readiness(
    experiment_config_path: str | Path,
    *,
    sample_cases: int = DEFAULT_SAMPLE_CASES,
) -> dict[str, Any]:
    """Return a best-effort readiness report for a large-scale experiment."""

    started = datetime.now(timezone.utc)
    errors: list[dict[str, Any]] = []
    config_path = Path(experiment_config_path)
    if not config_path.is_absolute():
        config_path = (PROJECT_ROOT / config_path).resolve()

    report: dict[str, Any] = {
        "schema_version": "fireagent-large-scale-readiness-v1",
        "generated_at_utc": started.isoformat(),
        "experiment_config_path": _rel(config_path),
        "experiment_id": None,
        "checks": {},
        "errors": errors,
        "ready_for_development_large_scale": False,
        "ready_for_formal_large_scale": False,
    }

    experiment: ExperimentConfig | None = None
    try:
        experiment = load_experiment_config(config_path)
        resolved = experiment.to_resolved_dict()
        report["experiment_id"] = experiment.experiment_id
        report["checks"]["config"] = {
            "ok": True,
            "schema_valid": True,
            "experiment_config_sha256": experiment_config_sha256(resolved),
            "experiment_type": experiment.experiment_type,
            "formal_mode": experiment.formal_mode,
            "source_path": _rel(experiment.source_path or config_path),
        }
    except Exception as exc:  # noqa: BLE001
        _error(errors, check="config", exc=exc, fatal=True)
        report["checks"]["config"] = {"ok": False, "schema_valid": False}

    raw_cases: list[dict[str, Any]] = []
    cases_ok = False
    dataset_sha: str | None = None
    if experiment is not None:
        try:
            cases_exists = experiment.cases_path.is_file()
            if cases_exists:
                raw_cases = read_jsonl(experiment.cases_path)
                dataset_sha = sha256_file(experiment.cases_path)
            case_ids = [str(case.get("case_id") or "") for case in raw_cases]
            duplicates = sorted(
                case_id for case_id in set(case_ids) if case_id and case_ids.count(case_id) > 1
            )
            _validated_sample, validation_errors = _validate_sampled_cases(
                raw_cases,
                sample_cases=sample_cases,
            )
            cases_ok = bool(cases_exists and raw_cases and not duplicates and not validation_errors)
            report["checks"]["cases"] = {
                "ok": cases_ok,
                "path": _rel(experiment.cases_path),
                "exists": cases_exists,
                "case_count": len(raw_cases),
                "duplicate_case_ids": duplicates,
                "sampled_case_count": min(len(raw_cases), max(int(sample_cases), 0)),
                "sample_validation_error_count": len(validation_errors),
                "sample_validation_errors": validation_errors[:10],
            }
            report["checks"]["dataset"] = {
                "ok": bool(cases_exists and dataset_sha),
                "path": _rel(experiment.cases_path),
                "dataset_sha256": dataset_sha,
            }
        except Exception as exc:  # noqa: BLE001
            _error(errors, check="cases", exc=exc)
            report["checks"]["cases"] = {"ok": False}
            report["checks"]["dataset"] = {"ok": False, "dataset_sha256": dataset_sha}

    runtime_config: Any = None
    if experiment is not None:
        try:
            runtime_config = load_runtime_config(experiment.runtime_config)
            report["checks"]["runtime_config"] = {
                "ok": True,
                "path": _rel(experiment.runtime_config),
                "runtime_config_sha256": config_fingerprint(runtime_config),
                "runtime_config_id": getattr(runtime_config, "config_id", None),
            }
        except Exception as exc:  # noqa: BLE001
            _error(errors, check="runtime_config", exc=exc)
            report["checks"]["runtime_config"] = {
                "ok": False,
                "path": _rel(experiment.runtime_config),
            }

    resources_ok = False
    resource_formal_eligible = False
    effective_bundle: Any = None
    if experiment is not None:
        try:
            base_bundle = load_resource_bundle(experiment.resource_config)
            effective_bundle, suppress_dynamic = apply_resource_ablation(
                base_bundle,
                list(experiment.disabled_resources),
            )
            manifest = build_resource_manifest(effective_bundle)
            ablation = compute_effective_resource_fingerprint(
                parent_bundle=base_bundle,
                filtered_bundle=effective_bundle,
                suppress_dynamic=suppress_dynamic,
                experiment_type=experiment.experiment_type,
                resource_ablation_id=experiment.resource_ablation_id,
                disabled_resources=list(experiment.disabled_resources),
            )
            resource_formal_eligible = bool(manifest.get("formal_resource_eligible"))
            resources_ok = True
            report["checks"]["resources"] = {
                "ok": True,
                "path": _rel(experiment.resource_config),
                "bundle_id": manifest.get("bundle_id"),
                "resource_bundle_sha256": manifest.get("resource_bundle_sha256"),
                "effective_resource_bundle_id": ablation.effective_resource_bundle_id,
                "effective_resource_bundle_sha256": ablation.effective_resource_bundle_sha256,
                "rule_count": ablation.effective_rule_count,
                "evidence_chunk_count": ablation.effective_evidence_chunk_count,
                "triple_count": ablation.effective_triple_count,
                "suppress_dynamic_snapshots": ablation.suppress_dynamic_snapshots,
                "formal_resource_eligible": resource_formal_eligible,
                "review_policy": manifest.get("review_policy"),
                "actual_review_status": manifest.get("actual_review_status"),
            }
        except Exception as exc:  # noqa: BLE001
            _error(errors, check="resources", exc=exc)
            report["checks"]["resources"] = {
                "ok": False,
                "path": _rel(experiment.resource_config),
            }

    if experiment is not None and raw_cases and effective_bundle is not None:
        try:
            report["checks"]["dynamic_state_snapshots"] = _validate_dynamic_snapshots(
                raw_cases,
                experiment=experiment,
                resource_bundle=effective_bundle,
            )
        except Exception as exc:  # noqa: BLE001
            _error(errors, check="dynamic_state_snapshots", exc=exc)
            report["checks"]["dynamic_state_snapshots"] = {"ok": False}

    if experiment is not None:
        try:
            scheduled_cases = raw_cases
            if experiment.max_cases is not None:
                scheduled_cases = scheduled_cases[: max(int(experiment.max_cases), 0)]
            sharded = select_shard(
                scheduled_cases,
                shard_count=experiment.shard_count,
                shard_index=experiment.shard_index,
            )
            unique_after_shard = len(sharded)
            repetitions = max(int(experiment.repetitions), 1)
            warmup_count = min(max(int(experiment.warmup_cases), 0), unique_after_shard)
            formal_execution_count = unique_after_shard * repetitions
            total_execution_count = warmup_count + formal_execution_count
            checkpoint_every = max(int(experiment.checkpoint_every), 1)
            report["checks"]["execution_plan"] = {
                "ok": True,
                "workers": experiment.workers,
                "shard_count": experiment.shard_count,
                "shard_index": experiment.shard_index,
                "unique_after_shard": unique_after_shard,
                "warmup_count": warmup_count,
                "repetitions": repetitions,
                "formal_execution_count_estimate": formal_execution_count,
                "estimated_output_rows": formal_execution_count,
                "total_execution_count_estimate": total_execution_count,
                "checkpoint_every": checkpoint_every,
                "checkpoint_batches": ceil(total_execution_count / checkpoint_every)
                if total_execution_count
                else 0,
                "preserve_input_order": experiment.preserve_input_order,
                "resume": experiment.resume,
            }
        except Exception as exc:  # noqa: BLE001
            _error(errors, check="execution_plan", exc=exc)
            report["checks"]["execution_plan"] = {"ok": False}

    try:
        git_clean = git_clean_at_start(PROJECT_ROOT)
        behind = behind_main_count(repo_root=PROJECT_ROOT)
        report["checks"]["git"] = {
            "ok": True,
            "clean": git_clean,
            "ahead_main_count": _git_ahead_main_count(PROJECT_ROOT),
            "behind_main_count": behind,
        }
    except Exception as exc:  # noqa: BLE001
        git_clean = False
        behind = None
        _error(errors, check="git", exc=exc)
        report["checks"]["git"] = {"ok": False, "clean": False, "behind_main_count": None}

    if experiment is not None and effective_bundle is not None:
        try:
            formal_gate = evaluate_formal_experiment_gate(
                experiment=experiment,
                resource_bundle=effective_bundle,
                git_clean=bool(report["checks"].get("git", {}).get("clean", False)),
                behind_main=report["checks"].get("git", {}).get("behind_main_count"),
            )
            report["checks"]["formal_gate"] = {
                "ok": True,
                **formal_gate_to_dict(formal_gate),
            }
        except Exception as exc:  # noqa: BLE001
            _error(errors, check="formal_gate", exc=exc)
            report["checks"]["formal_gate"] = {"ok": False}

    try:
        output_root = experiment.output_root if experiment is not None else PROJECT_ROOT / "outputs"
        usage_target = output_root if output_root.exists() else PROJECT_ROOT
        usage = shutil.disk_usage(usage_target)
        report["checks"]["disk"] = {
            "ok": True,
            "path": _rel(usage_target),
            "total_bytes": usage.total,
            "used_bytes": usage.used,
            "free_bytes": usage.free,
            "free_gb": round(usage.free / (1024**3), 3),
        }
    except Exception as exc:  # noqa: BLE001
        _error(errors, check="disk", exc=exc)
        report["checks"]["disk"] = {"ok": False}

    report["checks"]["api"] = _api_status(experiment)

    fatal_schema_errors = [item for item in errors if item.get("fatal")]
    config_ok = bool(report["checks"].get("config", {}).get("ok"))
    report["ready_for_development_large_scale"] = bool(
        config_ok and cases_ok and resources_ok and not fatal_schema_errors
    )
    formal_gate_payload = report["checks"].get("formal_gate") or {}
    report["ready_for_formal_large_scale"] = bool(
        report["ready_for_development_large_scale"]
        and formal_gate_payload.get("passed") is True
        and formal_gate_payload.get("formal_mode") is True
        and resource_formal_eligible
    )
    report["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    return report
