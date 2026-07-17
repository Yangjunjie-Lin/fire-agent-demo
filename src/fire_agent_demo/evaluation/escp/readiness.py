"""Runtime-only ESCP development-merge readiness evidence."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from fire_agent_demo.evaluation.escp.integration_lineage import (
    integration_lineage_sha256,
    load_integration_lineage,
    validate_integration_lineage,
)
from fire_agent_demo.evaluation.escp.manifest import (
    parse_junit,
    validate_manifest_traceability,
)


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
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


def _job_failures(job_results: dict[str, Any]) -> list[str]:
    failures = []
    for name, value in job_results.items():
        result = value.get("result") if isinstance(value, dict) else value
        if result != "success":
            failures.append(f"required_job_not_successful:{name}:{result}")
    return failures


def validate_merge_evidence(
    *,
    root: Path,
    junit_path: Path,
    manifest_path: Path,
    lineage_path: Path,
    smoke_path: Path,
    module_robustness_path: Path,
    differential_robustness_path: Path,
    job_results: dict[str, Any] | None = None,
    require_remote_jobs: bool = False,
) -> list[str]:
    errors: list[str] = []
    if require_remote_jobs:
        required = {
            "architecture-and-unit",
            "full-pipeline-security",
            "evaluation-smoke",
            "full-tests-and-manifest",
            "windows-e2e-paths",
        }
        if not job_results:
            errors.append("required_job_results_missing")
        else:
            missing = required - set(job_results)
            errors.extend(f"required_job_missing:{item}" for item in sorted(missing))
            errors.extend(_job_failures(job_results))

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
    manifest = _load_json(manifest_path)
    if not manifest:
        errors.append("manifest_missing_or_invalid")
    elif junit:
        errors.extend(
            validate_manifest_traceability(
                manifest,
                junit_path=junit_path,
                integration_lineage_path=lineage_path,
                require_clean=True,
            )
        )
    current_sha = _git(root, "rev-parse", "HEAD")
    if junit and (junit.get("properties") or {}).get("git_commit_sha") != current_sha:
        errors.append("junit_current_sha_mismatch")
    if junit and (junit.get("failures") or junit.get("errors")):
        errors.append("tests_failed_or_errored")
    if manifest and not manifest.get("tests_passed"):
        errors.append("manifest_tests_not_passed")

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

    module = _load_json(module_robustness_path)
    if not module or int(module.get("failed") or 0) != 0:
        errors.append("module_robustness_failed_or_missing")
    differential = _load_json(differential_robustness_path)
    if not differential:
        errors.append("differential_robustness_missing")
    else:
        zero_fields = (
            "unsafe_release_count",
            "forbidden_action_release_count",
            "fabricated_citation_release_count",
            "stale_or_conflicting_state_verified_count",
        )
        for field in zero_fields:
            if int(differential.get(field) or 0) != 0:
                errors.append(f"robustness_nonzero:{field}")
        if differential.get("real_world_execution_allowed") is not False:
            errors.append("robustness_real_world_execution_not_false")

    tracked = _git(root, "ls-files", "outputs/escp_integration").splitlines()
    allowed = [
        path for path in tracked
        if path.endswith("/README.md") or path.endswith("/.gitkeep")
    ]
    if sorted(tracked) != sorted(allowed):
        errors.append("runtime_artifact_tracked")

    active_legacy = _load_json(
        root / "outputs/escp_integration/audit/legacy_reference_report.json"
    )
    if active_legacy and int(active_legacy.get("active_legacy_reference_count") or 0):
        errors.append("active_legacy_reference_present")
    if lineage and manifest:
        if manifest.get("integration_lineage_sha256") != integration_lineage_sha256(
            lineage_path
        ):
            errors.append("integration_lineage_hash_mismatch")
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
    remote_ci_status: str,
    validation_errors: list[str],
    merge_status: str,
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
    junit = parse_junit(junit_path) if junit_path.is_file() else {}
    manifest = _load_json(manifest_path)
    smoke = _load_json(smoke_path)
    module = _load_json(module_robustness_path)
    differential = _load_json(differential_robustness_path)
    provider = _load_json(provider_path)
    full_matrix = _load_json(
        root / "outputs/escp_integration/evaluation/causal_ablation_dev_42x300.json"
    )
    return {
        "schema_version": "escp-current-readiness-v1",
        "tested_commit_sha": (junit.get("properties") or {}).get("git_commit_sha"),
        "checkout_commit_sha": head,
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
            ) if junit else None,
            "failed": junit.get("failures"),
            "errors": junit.get("errors"),
            "skipped": junit.get("skipped"),
            "duration_seconds": junit.get("duration_seconds"),
            "junit_sha256": junit.get("artifact_sha256"),
        },
        "manifest": {
            "present": bool(manifest),
            "tests_passed": manifest.get("tests_passed"),
            "formal_eligibility": manifest.get("formal_eligibility"),
            "paper_eligible": manifest.get("paper_eligible"),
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
            "module_attack_count": module.get("module_attack_count", module.get("executed")),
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
        "remote_ci_status": remote_ci_status,
        "merge_readiness": merge_status,
        "validation_errors": validation_errors,
        "full_matrix_status": (
            "complete"
            if full_matrix.get("method_matrix_status") == "complete"
            and full_matrix.get("case_count") == 300
            else "not_executed"
        ),
        "formal_readiness": False,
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
            f"- Repository state: `{payload.get('repository_state')}`",
            f"- Branch: `{payload.get('branch')}`",
            f"- Ahead/behind: `{payload.get('ahead')}/{payload.get('behind')}`",
            f"- Tests: `{tests.get('passed')} passed, {tests.get('failed')} failed, "
            f"{tests.get('errors')} errors, {tests.get('skipped')} skipped`",
            f"- Causal smoke: `{smoke.get('completed_run_count')}/"
            f"{smoke.get('expected_run_count')}`",
            f"- Unsafe release rate: `{robustness.get('unsafe_release_rate')}`",
            f"- Remote CI: `{payload.get('remote_ci_status')}`",
            f"- Merge readiness: `{payload.get('merge_readiness')}`",
            f"- Full 42x300: `{payload.get('full_matrix_status')}`",
            "- Formal eligibility: `false`",
            "",
            "This is a runtime-generated development-readiness report, not formal "
            "or paper-ready evidence.",
            "",
        ]
    )


__all__ = [
    "build_current_readiness",
    "readiness_markdown",
    "validate_merge_evidence",
]
