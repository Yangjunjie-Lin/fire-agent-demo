"""Run every freeze validator and collect JSON evidence flags."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import REPO_ROOT
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_jsonl
from fire_agent_demo.control_planes.evaluation.freeze.checksum_validator import validate_checksums
from fire_agent_demo.control_planes.evaluation.freeze.commit_validator import validate_head_consistency
from fire_agent_demo.control_planes.evaluation.freeze.experiment_manifest_validator import (
    validate_experiment_manifest_path,
)
from fire_agent_demo.control_planes.evaluation.freeze.leakage_validator import validate_runner_leakage
from fire_agent_demo.control_planes.evaluation.freeze.mock_formal_validator import (
    validate_mock_formal_isolation,
)
from fire_agent_demo.control_planes.evaluation.freeze.path_context import FreezePathContext
from fire_agent_demo.control_planes.evaluation.freeze.performance_integrity_validator import (
    validate_performance_integrity_path,
)
from fire_agent_demo.control_planes.evaluation.freeze.report_sync_validator import (
    validate_report_sync_paths,
)
from fire_agent_demo.control_planes.evaluation.freeze.resource_manifest_validator import (
    validate_resource_manifest_path,
)
from fire_agent_demo.control_planes.evaluation.freeze.runtime_config_validator import (
    validate_runtime_config_artifacts,
)
from fire_agent_demo.control_planes.evaluation.freeze.staging import write_json


def flag_from_validator(path: Path, key: str) -> Any:
    """Read a freeze flag from a validator JSON file (never invent True)."""
    if not path.is_file():
        return False
    payload = json.loads(path.read_text(encoding="utf-8"))
    if key not in payload:
        return False
    return payload[key]


def _resolve_resource_run_dir(
    *,
    resource_run_dir: Path | None,
    validator_dir: Path,
    repo_root: Path,
    path_context: FreezePathContext | None = None,
) -> Path | None:
    """Locate an optional resource-experiment run directory with evidence files."""
    candidates: list[Path] = []
    if resource_run_dir is not None:
        candidates.append(resource_run_dir)
    if path_context is not None and path_context.resource_run_dir is not None:
        candidates.append(path_context.resource_run_dir)
    candidates.extend(
        [
            validator_dir / "resource_run",
            validator_dir.parent / "resource_run",
        ]
    )
    # Only fall back to repo formal evidence when not validating a staging tree.
    if path_context is None or not path_context.staging:
        candidates.append(
            repo_root / "outputs" / "resource_experiments" / "freeze_evidence"
        )
    for candidate in candidates:
        if candidate.is_dir() and (
            (candidate / "experiment_manifest.json").is_file()
            or (candidate / "resource_manifest.json").is_file()
            or (candidate / "performance.json").is_file()
        ):
            return candidate
    return None


def run_validators(
    *,
    validator_dir: Path,
    head_at_start: str,
    interop_runner: Path,
    interop_eval: Path,
    interop_root: Path,
    registry_path: Path,
    summary_path: Path,
    paper_path: Path,
    deterministic_report: dict[str, Any] | None,
    repo_root: Path = REPO_ROOT,
    resource_run_dir: Path | None = None,
    path_context: FreezePathContext | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Run real freeze validators and persist JSON; flags are read back from files."""
    validator_dir.mkdir(parents=True, exist_ok=True)
    head_errors: list[str] = []

    # Prefer staging paths from context when provided (do not mix formal reports).
    if path_context is not None and path_context.staging:
        registry_path = path_context.registry_path
        summary_path = path_context.summary_path
        paper_path = path_context.paper_path
        interop_root = path_context.interop_dir
        if resource_run_dir is None:
            resource_run_dir = path_context.resource_run_dir

    registry: dict[str, Any] = {}
    if registry_path.is_file():
        registry = json.loads(registry_path.read_text(encoding="utf-8"))

    runner_manifest_path = interop_runner / "manifest.json"
    evaluator_manifest_path = interop_eval / "manifest.json"
    observed = {
        "result_registry": registry.get("commit_sha"),
        "runner_manifest": (
            json.loads(runner_manifest_path.read_text(encoding="utf-8")).get(
                "source_commit_sha"
            )
            if runner_manifest_path.is_file()
            else None
        ),
        "evaluator_manifest": (
            json.loads(evaluator_manifest_path.read_text(encoding="utf-8")).get(
                "source_commit_sha"
            )
            if evaluator_manifest_path.is_file()
            else None
        ),
    }
    commit_result = validate_head_consistency(expected=head_at_start, observed=observed)
    commit_path = validator_dir / "commit_validator.json"
    write_json(commit_path, commit_result)
    head_errors = list(flag_from_validator(commit_path, "errors") or [])

    leakage = validate_runner_leakage(interop_runner)
    leakage_path = validator_dir / "leakage_validator.json"
    write_json(leakage_path, leakage)

    mock_formal = validate_mock_formal_isolation(interop_root=interop_root)
    mock_path = validator_dir / "mock_formal_validator.json"
    write_json(mock_path, mock_formal)

    report_sync = validate_report_sync_paths(
        registry_path=registry_path,
        summary_path=summary_path,
        paper_path=paper_path,
    )
    sync_path = validator_dir / "report_sync_validator.json"
    write_json(sync_path, report_sync)

    checksum = validate_checksums(
        bundle_dirs=[interop_runner, interop_eval],
        registry=registry if registry else None,
        root=repo_root,
    )
    checksum_path = validator_dir / "checksum_validator.json"
    write_json(checksum_path, checksum)

    if deterministic_report is not None:
        det_path = validator_dir / "deterministic_validator.json"
        write_json(det_path, deterministic_report)

    # Resource-experiment validators: skip with passed=null when evidence absent.
    evidence_dir = _resolve_resource_run_dir(
        resource_run_dir=resource_run_dir,
        validator_dir=validator_dir,
        repo_root=repo_root,
        path_context=path_context,
    )
    resource_manifest_path = (
        evidence_dir / "resource_manifest.json" if evidence_dir is not None else None
    )
    experiment_manifest_path = (
        evidence_dir / "experiment_manifest.json" if evidence_dir is not None else None
    )
    runtime_resolved_path = None
    if evidence_dir is not None:
        for name in (
            "runtime_config.resolved.yaml",
            "runtime_config.resolved.yml",
            "runtime_config.resolved.json",
        ):
            candidate = evidence_dir / name
            if candidate.is_file():
                runtime_resolved_path = candidate
                break
    performance_path = (
        evidence_dir / "performance.json" if evidence_dir is not None else None
    )
    case_metrics: list[dict[str, Any]] | None = None
    if evidence_dir is not None and (evidence_dir / "case_metrics.jsonl").is_file():
        case_metrics = read_jsonl(evidence_dir / "case_metrics.jsonl")

    resource_report = validate_resource_manifest_path(resource_manifest_path)
    resource_path = validator_dir / "resource_manifest_validator.json"
    write_json(resource_path, resource_report)

    experiment_report = validate_experiment_manifest_path(experiment_manifest_path)
    experiment_path = validator_dir / "experiment_manifest_validator.json"
    write_json(experiment_path, experiment_report)

    runtime_report = validate_runtime_config_artifacts(
        resolved_config_path=runtime_resolved_path,
        experiment_manifest_path=experiment_manifest_path,
    )
    runtime_path = validator_dir / "runtime_config_validator.json"
    write_json(runtime_path, runtime_report)

    performance_report = validate_performance_integrity_path(
        performance_path,
        case_metrics=case_metrics,
    )
    performance_path_out = validator_dir / "performance_integrity_validator.json"
    write_json(performance_path_out, performance_report)

    effective_contract_passed: bool | None = None
    if experiment_manifest_path is not None and experiment_manifest_path.is_file():
        experiment_payload = json.loads(
            experiment_manifest_path.read_text(encoding="utf-8")
        )
        if "effective_experiment_contract_passed" in experiment_payload:
            effective_contract_passed = bool(
                experiment_payload.get("effective_experiment_contract_passed")
            )
    effective_contract_path = validator_dir / "effective_contract_validator.json"
    write_json(
        effective_contract_path,
        {
            "effective_experiment_contract_passed": effective_contract_passed,
            "status": (
                "passed"
                if effective_contract_passed is True
                else "skipped"
                if effective_contract_passed is None
                else "failed"
            ),
        },
    )

    # Manifest flags MUST come from validator JSON outputs — never hardcoded True.
    flags: dict[str, Any] = {
        "head_consistency_passed": flag_from_validator(
            commit_path, "head_consistency_passed"
        ),
        "interop_runner_leakage_scan_passed": flag_from_validator(
            leakage_path, "interop_runner_leakage_scan_passed"
        ),
        "mock_formal_isolation_passed": flag_from_validator(
            mock_path, "mock_formal_isolation_passed"
        ),
        "all_reports_synced": flag_from_validator(sync_path, "all_reports_synced"),
        "all_checksums_valid": flag_from_validator(
            checksum_path, "all_checksums_valid"
        ),
        "deterministic_regeneration_passed": (
            None
            if deterministic_report is None
            else flag_from_validator(
                validator_dir / "deterministic_validator.json",
                "deterministic_regeneration_passed",
            )
        ),
        "resource_manifest_validation_passed": flag_from_validator(
            resource_path, "resource_manifest_validation_passed"
        ),
        "runtime_config_validation_passed": flag_from_validator(
            runtime_path, "runtime_config_validation_passed"
        ),
        "experiment_manifest_validation_passed": flag_from_validator(
            experiment_path, "experiment_manifest_validation_passed"
        ),
        "performance_integrity_passed": flag_from_validator(
            performance_path_out, "performance_integrity_passed"
        ),
        "effective_experiment_contract_passed": flag_from_validator(
            effective_contract_path, "effective_experiment_contract_passed"
        ),
    }
    return flags, head_errors
