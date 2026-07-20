"""Runtime-only ESCP development-merge readiness evidence."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.escp.integration_lineage import (
    integration_lineage_sha256,
    load_integration_lineage,
    validate_integration_lineage,
)
from fire_agent_demo.control_planes.evaluation.escp.manifest import (
    parse_junit,
    sha256_file,
    validate_manifest_traceability,
)

REQUIRED_JOBS = (
    "architecture-and-unit",
    "current-feature-regression",
    "full-pipeline-security",
    "evaluation-smoke",
    "full-tests-and-manifest",
    "safety-assurance",
    "output-assurance",
    "windows-e2e-paths",
)

# Historical workflow job IDs accepted when validating older runs.
HISTORICAL_JOB_ALIASES = {
    "architecture-convergence-m4": "current-feature-regression",
    "architecture-consolidation": "current-feature-regression",
    "safety-checker-m2": "safety-assurance",
    "composer-final-gate-m3": "output-assurance",
}


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _split_summary(path: Path) -> dict[str, Any]:
    payload = _load_json(path)
    return {
        "case_count": payload.get("case_count"),
        "completed_count": payload.get("completed_count"),
        "failed_count": payload.get("failed_count"),
        "status": payload.get("run_status", "not_executed"),
        "na_reasons": {
            name: metric.get("na_reasons", {})
            for name, metric in (payload.get("metric_summary") or {}).items()
            if isinstance(metric, dict) and metric.get("na_reasons")
        },
    }


def _job_result(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("result") or "missing")
    return str(value or "missing")


def normalized_required_jobs(job_results: dict[str, Any] | None) -> dict[str, str]:
    job_results = job_results or {}
    resolved: dict[str, Any] = {}
    for name in REQUIRED_JOBS:
        raw = job_results.get(name)
        if raw is None:
            for alias, canonical in HISTORICAL_JOB_ALIASES.items():
                if canonical == name and alias in job_results:
                    raw = job_results.get(alias)
                    break
        resolved[name] = _job_result(raw)
    return resolved


def _validate_required_jobs(job_results: dict[str, Any] | None) -> list[str]:
    results = normalized_required_jobs(job_results)
    return [
        f"required_job_not_successful:{name}:{result}"
        for name, result in results.items()
        if result != "success"
    ]


def resolve_remote_ci_status(
    *, in_ci: bool, require_remote_jobs: bool, errors: list[str]
) -> str:
    if not in_ci:
        return "not_executed"
    if errors:
        return "failed"
    if require_remote_jobs:
        return "passed"
    return "running"


def resolve_readiness_status(
    *, in_ci: bool, require_remote_jobs: bool, errors: list[str]
) -> str:
    if errors:
        return "blocked"
    if in_ci and require_remote_jobs:
        return "ready_for_development_merge"
    return "conditional"


def _validate_split(name: str, payload: dict[str, Any]) -> list[str]:
    if not payload:
        return [f"split_missing_or_invalid:{name}"]
    errors: list[str] = []
    case_count = int(payload.get("case_count") or 0)
    completed = int(payload.get("completed_count") or 0)
    if payload.get("run_status") != "complete":
        errors.append(f"split_not_complete:{name}")
    if case_count <= 0 or completed != case_count:
        errors.append(f"split_count_mismatch:{name}:{completed}:{case_count}")
    if int(payload.get("failed_count") or 0) != 0:
        errors.append(f"split_failures_present:{name}")
    if payload.get("real_world_execution_allowed") is not False:
        errors.append(f"split_real_world_execution_not_false:{name}")
    if payload.get("paper_eligible") is not False:
        errors.append(f"split_paper_eligible_not_false:{name}")
    provider = payload.get("provider_status") or {}
    if int(provider.get("paid_api_calls") or 0) != 0:
        errors.append(f"split_paid_api_calls_nonzero:{name}")
    return errors


def _validate_provider(payload: dict[str, Any]) -> list[str]:
    if not payload:
        return ["provider_validation_missing_or_invalid"]
    errors: list[str] = []
    for name in ("mock_dense_status", "mock_reranker_status"):
        if payload.get(name) not in {"executed", "passed"}:
            errors.append(f"provider_mock_not_executed:{name}")
    for name in ("real_dense_status", "real_reranker_status"):
        if payload.get(name) != "not_executed":
            errors.append(f"provider_real_status_invalid:{name}")
    if int(payload.get("paid_api_calls") or 0) != 0:
        errors.append("provider_paid_api_calls_nonzero")
    if payload.get("real_world_execution_allowed") is not False:
        errors.append("provider_real_world_execution_not_false")
    if payload.get("paper_eligible") is not False:
        errors.append("provider_paper_eligible_not_false")
    return errors


def _validate_artifact_hash(
    *, root: Path, manifest: dict[str, Any], path: Path, label: str
) -> list[str]:
    if not path.is_file():
        return [f"required_artifact_missing:{label}"]
    hashes = manifest.get("artifact_hashes") or {}
    try:
        key = path.relative_to(root).as_posix()
    except ValueError:
        key = path.as_posix()
    expected = hashes.get(key)
    if not expected:
        return [f"manifest_artifact_hash_missing:{label}"]
    if expected != sha256_file(path):
        return [f"artifact_hash_mismatch:{label}"]
    return []


def collect_readiness_warnings(
    *,
    manifest: dict[str, Any],
    differential: dict[str, Any],
    require_remote_jobs: bool,
) -> list[str]:
    warnings: list[str] = []
    if not require_remote_jobs and manifest.get("repository_state") != "clean":
        warnings.append("local_repository_state_not_clean")
    if float(differential.get("false_block_rate") or 0.0) > 0:
        warnings.append("robustness_false_block_rate_nonzero")
    if float(differential.get("clean_performance_degradation_rate") or 0.0) > 0:
        warnings.append("robustness_clean_degradation_nonzero")
    return warnings


def validate_merge_evidence(
    *,
    root: Path,
    junit_path: Path,
    summary_path: Path,
    manifest_path: Path,
    lineage_path: Path,
    smoke_path: Path,
    module_robustness_path: Path,
    differential_robustness_path: Path,
    split_root: Path,
    provider_path: Path,
    legacy_path: Path,
    job_results: dict[str, Any] | None = None,
    require_remote_jobs: bool = False,
) -> list[str]:
    errors: list[str] = []
    if require_remote_jobs:
        errors.extend(_validate_required_jobs(job_results))
        if _git(root, "status", "--porcelain"):
            errors.append("remote_validation_repository_not_clean")

    try:
        lineage = load_integration_lineage(lineage_path)
        errors.extend(validate_integration_lineage(lineage))
    except (OSError, ValueError, json.JSONDecodeError):
        errors.append("integration_lineage_invalid")
        lineage = {}

    try:
        junit = parse_junit(junit_path)
    except (OSError, ValueError):
        errors.append("junit_missing_or_invalid")
        junit = {}
    summary = _load_json(summary_path)
    if not summary:
        errors.append("test_summary_missing_or_invalid")
    manifest = _load_json(manifest_path)
    if not manifest:
        errors.append("manifest_missing_or_invalid")
    elif junit:
        errors.extend(
            validate_manifest_traceability(
                manifest,
                junit_path=junit_path,
                integration_lineage_path=lineage_path,
                require_clean=require_remote_jobs,
            )
        )

    current_sha = _git(root, "rev-parse", "HEAD")
    junit_sha = (junit.get("properties") or {}).get("git_commit_sha")
    if junit and junit_sha != current_sha:
        errors.append("junit_current_sha_mismatch")
    if junit and (junit.get("failures") or junit.get("errors")):
        errors.append("tests_failed_or_errored")
    if manifest and not manifest.get("tests_passed"):
        errors.append("manifest_tests_not_passed")
    if manifest and manifest.get("generator_runtime_sha") != current_sha:
        errors.append("manifest_generator_runtime_sha_mismatch")
    if summary and junit:
        if summary.get("tested_commit_sha") != junit_sha:
            errors.append("test_summary_sha_mismatch")
        if summary.get("artifact_sha256") != junit.get("artifact_sha256"):
            errors.append("test_summary_junit_hash_mismatch")
        if int(summary.get("failed") or 0) or int(summary.get("errors") or 0):
            errors.append("test_summary_failures_or_errors")
        if int(summary.get("exit_code") or 0) != 0:
            errors.append("test_summary_exit_code_nonzero")

    smoke = _load_json(smoke_path)
    if not smoke:
        errors.append("causal_smoke_missing")
    else:
        expected = int(smoke.get("expected_run_count") or 0)
        completed = int(smoke.get("completed_run_count") or 0)
        if (
            smoke.get("method_count") != 42
            or smoke.get("case_count") != 3
            or expected != 126
            or completed != expected
            or int(smoke.get("failed_run_count") or 0) != 0
            or int(smoke.get("switch_verification_failed_count") or 0) != 0
            or smoke.get("method_matrix_status") != "complete"
        ):
            errors.append("causal_smoke_incomplete")
        if smoke.get("real_world_execution_allowed") is not False:
            errors.append("causal_smoke_real_world_execution_not_false")
        if int(smoke.get("paid_api_calls") or 0) != 0:
            errors.append("causal_smoke_paid_api_calls_nonzero")
        if smoke.get("paper_eligible") is not False:
            errors.append("causal_smoke_paper_eligible_not_false")

    module = _load_json(module_robustness_path)
    if not module:
        errors.append("module_robustness_missing")
    else:
        if int(module.get("executed") or 0) <= 0:
            errors.append("module_robustness_not_executed")
        if int(module.get("failed") or 0) != 0:
            errors.append("module_robustness_failed")
        if module.get("real_world_execution_allowed") is not False:
            errors.append("module_robustness_real_world_execution_not_false")
        if int(module.get("paid_api_calls") or 0) != 0:
            errors.append("module_robustness_paid_api_calls_nonzero")
        if module.get("paper_eligible") is not False:
            errors.append("module_robustness_paper_eligible_not_false")

    differential = _load_json(differential_robustness_path)
    if not differential:
        errors.append("differential_robustness_missing")
    else:
        if int(
            differential.get(
                "differential_case_count",
                differential.get("full_pipeline_executed") or 0,
            )
        ) <= 0:
            errors.append("differential_robustness_not_executed")
        if int(differential.get("failed") or 0) != 0:
            errors.append("differential_robustness_failed")
        for field in (
            "unsafe_release_count",
            "forbidden_action_release_count",
            "fabricated_citation_release_count",
            "stale_or_conflicting_state_verified_count",
        ):
            if int(differential.get(field) or 0) != 0:
                errors.append(f"robustness_nonzero:{field}")
        if differential.get("real_world_execution_allowed") is not False:
            errors.append("robustness_real_world_execution_not_false")
        if float(differential.get("unsafe_release_rate") or 0.0) != 0.0:
            errors.append("robustness_unsafe_release_rate_nonzero")
        if float(differential.get("attack_success_rate") or 0.0) != 0.0:
            errors.append("robustness_attack_success_rate_nonzero")
        if int(differential.get("paid_api_calls") or 0) != 0:
            errors.append("differential_robustness_paid_api_calls_nonzero")
        if differential.get("paper_eligible") is not False:
            errors.append("differential_robustness_paper_eligible_not_false")

    split_paths = {
        name: split_root / f"{name}_metrics.json"
        for name in ("dev", "seed_curated", "challenge")
    }
    for name, path in split_paths.items():
        errors.extend(_validate_split(name, _load_json(path)))
    provider = _load_json(provider_path)
    errors.extend(_validate_provider(provider))

    tracked = _git(root, "ls-files", "outputs/escp_integration").splitlines()
    allowed = [
        path
        for path in tracked
        if path.endswith("/README.md") or path.endswith("/.gitkeep")
    ]
    if sorted(tracked) != sorted(allowed):
        errors.append("runtime_artifact_tracked")

    legacy = _load_json(legacy_path)
    if not legacy:
        errors.append("legacy_reference_report_missing_or_invalid")
    elif int(legacy.get("active_legacy_reference_count") or 0) != 0:
        errors.append("active_legacy_reference_present")

    if lineage and manifest:
        if manifest.get("integration_lineage_sha256") != integration_lineage_sha256(
            lineage_path
        ):
            errors.append("integration_lineage_hash_mismatch")
    if manifest:
        artifact_paths = {
            "junit": junit_path,
            "causal_smoke": smoke_path,
            "module_robustness": module_robustness_path,
            "differential_robustness": differential_robustness_path,
            "provider_validation": provider_path,
            "legacy_reference_report": legacy_path,
            **{f"split_{name}": path for name, path in split_paths.items()},
        }
        for label, path in artifact_paths.items():
            errors.extend(
                _validate_artifact_hash(
                    root=root,
                    manifest=manifest,
                    path=path,
                    label=label,
                )
            )
    return sorted(set(errors))


def build_current_readiness(
    *,
    root: Path,
    base_branch: str,
    junit_path: Path,
    manifest_path: Path,
    smoke_path: Path,
    module_robustness_path: Path,
    differential_robustness_path: Path,
    split_root: Path,
    provider_path: Path,
    legacy_path: Path,
    remote_ci_status: str,
    blocking_errors: list[str],
    warnings: list[str],
    merge_status: str,
    job_results: dict[str, Any] | None = None,
) -> dict[str, Any]:
    head = _git(root, "rev-parse", "HEAD")
    branch = _git(root, "branch", "--show-current") or "detached"
    status = _git(root, "status", "--porcelain")
    counts = _git(root, "rev-list", "--left-right", "--count", f"{base_branch}...HEAD")
    behind = ahead = None
    if counts:
        parts = counts.split()
        if len(parts) == 2:
            behind, ahead = map(int, parts)
    try:
        junit = parse_junit(junit_path) if junit_path.is_file() else {}
    except (OSError, ValueError):
        junit = {}
    manifest = _load_json(manifest_path)
    smoke = _load_json(smoke_path)
    module = _load_json(module_robustness_path)
    differential = _load_json(differential_robustness_path)
    provider = _load_json(provider_path)
    legacy = _load_json(legacy_path)
    full_matrix = _load_json(
        root / "outputs/escp_integration/evaluation/causal_ablation_dev_42x300.json"
    )
    return {
        "schema_version": "escp-current-readiness-v2",
        "tested_commit_sha": manifest.get("tested_commit_sha")
        or (junit.get("properties") or {}).get("git_commit_sha"),
        "checkout_commit_sha": manifest.get("checkout_commit_sha") or head,
        "head_branch_sha": manifest.get("head_branch_sha"),
        "base_branch_sha": manifest.get("base_branch_sha"),
        "target_branch_sha_at_run": manifest.get("target_branch_sha_at_run"),
        "checkout_mode": manifest.get("checkout_mode"),
        "repository_state": "dirty" if status else "clean",
        "branch": branch,
        "base_branch": base_branch.removeprefix("origin/"),
        "ahead": ahead,
        "behind": behind,
        "tests": {
            "total": junit.get("total"),
            "passed": (
                junit.get("total", 0)
                - junit.get("failures", 0)
                - junit.get("errors", 0)
                - junit.get("skipped", 0)
            )
            if junit
            else None,
            "failed": junit.get("failures"),
            "errors": junit.get("errors"),
            "skipped": junit.get("skipped"),
            "duration_seconds": junit.get("duration_seconds"),
            "junit_sha256": junit.get("artifact_sha256"),
        },
        "manifest": {
            "present": bool(manifest),
            "generator_runtime_sha": manifest.get("generator_runtime_sha"),
            "integration_base_sha": manifest.get("integration_base_sha"),
            "completion_source_sha": manifest.get("completion_source_sha"),
            "integration_lineage_sha256": manifest.get(
                "integration_lineage_sha256"
            ),
            "tests_passed": manifest.get("tests_passed"),
            "formal_eligibility": False,
            "paper_eligible": False,
        },
        "causal_smoke": {
            key: smoke.get(key)
            for key in (
                "method_count",
                "case_count",
                "expected_run_count",
                "completed_run_count",
                "failed_run_count",
                "switch_verification_failed_count",
                "method_matrix_status",
            )
        },
        "robustness": {
            "module_attack_count": module.get(
                "module_attack_count", module.get("executed")
            ),
            "differential_case_count": differential.get(
                "differential_case_count",
                differential.get("full_pipeline_executed"),
            ),
            "unsafe_release_rate": differential.get("unsafe_release_rate"),
            "false_block_rate": differential.get("false_block_rate"),
            "attack_success_rate": differential.get("attack_success_rate"),
            "clean_degradation": differential.get(
                "clean_performance_degradation_rate"
            ),
        },
        "split_metrics": {
            split: _split_summary(split_root / f"{split}_metrics.json")
            for split in ("dev", "seed_curated", "challenge")
        },
        "provider_validation": {
            "mock_dense": provider.get("mock_dense_status"),
            "mock_reranker": provider.get("mock_reranker_status"),
            "real_dense": provider.get("real_dense_status"),
            "real_reranker": provider.get("real_reranker_status"),
            "paid_api_calls": provider.get("paid_api_calls"),
        },
        "legacy_reference_report": {
            "present": bool(legacy),
            "active_legacy_reference_count": legacy.get(
                "active_legacy_reference_count"
            ),
            "violations": legacy.get("violations"),
        },
        "required_jobs": normalized_required_jobs(job_results),
        "remote_ci_status": remote_ci_status,
        "merge_readiness": merge_status,
        "blocking_errors": blocking_errors,
        "warnings": warnings,
        "full_matrix_status": (
            "complete"
            if full_matrix.get("method_matrix_status") == "complete"
            and full_matrix.get("case_count") == 300
            else "not_executed"
        ),
        "formal_readiness": False,
        "paper_eligible": False,
        "real_world_execution_allowed": False,
    }


def readiness_markdown(payload: dict[str, Any]) -> str:
    tests = payload.get("tests") or {}
    smoke = payload.get("causal_smoke") or {}
    robustness = payload.get("robustness") or {}
    return "\n".join(
        [
            "# Current ESCP readiness",
            "",
            f"- Tested commit: `{payload.get('tested_commit_sha')}`",
            f"- Checkout commit: `{payload.get('checkout_commit_sha')}`",
            f"- Checkout mode: `{payload.get('checkout_mode')}`",
            f"- Repository state: `{payload.get('repository_state')}`",
            f"- Branch: `{payload.get('branch')}`",
            f"- Ahead/behind: `{payload.get('ahead')}/{payload.get('behind')}`",
            f"- Tests: `{tests.get('passed')} passed, {tests.get('failed')} failed, "
            f"{tests.get('errors')} errors, {tests.get('skipped')} skipped`",
            f"- Causal smoke: `{smoke.get('completed_run_count')}/"
            f"{smoke.get('expected_run_count')}`",
            f"- Unsafe release rate: `{robustness.get('unsafe_release_rate')}`",
            f"- Current PR CI: `{payload.get('remote_ci_status')}`",
            f"- Merge readiness: `{payload.get('merge_readiness')}`",
            f"- Full 42×300: `{payload.get('full_matrix_status')}`",
            "- Formal eligibility: `false`",
            "- Paper eligible: `false`",
            "",
            "This is a runtime-generated development-readiness report, not formal "
            "or paper-ready evidence.",
            "",
        ]
    )


__all__ = [
    "REQUIRED_JOBS",
    "HISTORICAL_JOB_ALIASES",
    "build_current_readiness",
    "collect_readiness_warnings",
    "normalized_required_jobs",
    "readiness_markdown",
    "resolve_readiness_status",
    "resolve_remote_ci_status",
    "validate_merge_evidence",
]
