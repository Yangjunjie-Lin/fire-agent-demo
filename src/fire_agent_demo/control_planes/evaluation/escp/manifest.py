"""Runtime-only JUnit and development manifest generation."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.shared.config import config_fingerprint, load_runtime_config
from fire_agent_demo.control_planes.evaluation.escp.integration_lineage import (
    integration_lineage_sha256,
    load_integration_lineage,
    validate_integration_lineage,
)
from fire_agent_demo.shared.resources.loader import load_resource_bundle


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _valid_sha(value: Any) -> bool:
    text = str(value or "")
    return len(text) == 40 and all(item in "0123456789abcdef" for item in text)


def parse_junit(path: Path) -> dict[str, Any]:
    root = ET.parse(path).getroot()
    suites = list(root.findall("testsuite")) if root.tag == "testsuites" else [root]
    properties: dict[str, str] = {}
    for suite in suites:
        properties.update({
            str(item.get("name")): str(item.get("value"))
            for item in suite.findall("./properties/property")
            if item.get("name")
        })
    return {
        "total": sum(int(suite.get("tests") or 0) for suite in suites),
        "failures": sum(int(suite.get("failures") or 0) for suite in suites),
        "errors": sum(int(suite.get("errors") or 0) for suite in suites),
        "skipped": sum(int(suite.get("skipped") or 0) for suite in suites),
        "duration_seconds": round(sum(float(suite.get("time") or 0.0) for suite in suites), 6),
        "properties": properties,
        "artifact_sha256": sha256_file(path),
    }


def git_sha(root: Path) -> str | None:
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def git_ref_sha(root: Path, ref: str) -> str | None:
    result = subprocess.run(
        ["git", "rev-parse", "--verify", ref],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    value = result.stdout.strip()
    return value if result.returncode == 0 and len(value) == 40 else None


def working_tree_diff_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    diff = subprocess.run(
        ["git", "diff", "--binary", "HEAD"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    digest.update(diff.stdout)
    untracked = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"],
        cwd=root,
        capture_output=True,
        check=False,
    )
    for raw_relative in sorted(filter(None, untracked.stdout.split(b"\0"))):
        relative = os.fsdecode(raw_relative)
        path = root / relative
        digest.update(raw_relative)
        digest.update(b"\0")
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def _file_hashes(root: Path, paths: list[Path]) -> dict[str, str]:
    return {
        str(path.relative_to(root)).replace("\\", "/"): sha256_file(path)
        for path in paths if path.is_file()
    }


def _artifact_label(root: Path, path: Path) -> str:
    try:
        return str(path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return f"runtime/{path.name}"


def build_manifest(
    *,
    root: Path,
    junit_path: Path,
    source_commit_sha: str,
    repository_state: str,
    test_exit_code: int,
    ci_run_id: str | None = None,
    ci_run_attempt: str | None = None,
    workflow_name: str | None = None,
    workflow_event: str | None = None,
    artifact_generated_after_checkout: bool = True,
    target_branch_sha: str | None = None,
    integration_lineage_path: Path | None = None,
    checkout_commit_sha: str | None = None,
    head_branch_sha: str | None = None,
    base_branch_sha: str | None = None,
    checkout_mode: str | None = None,
    github_head_ref: str | None = None,
    github_base_ref: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    if repository_state not in {"clean", "dirty", "unknown"}:
        raise ValueError("repository_state must be clean, dirty, or unknown")
    if len(source_commit_sha) != 40 or any(item not in "0123456789abcdefABCDEF" for item in source_commit_sha):
        raise ValueError("source_commit_sha must be a full 40-character Git SHA")
    integration_lineage_path = (
        integration_lineage_path
        or root / "configs/escp/integration_lineage_v1.json"
    )
    lineage = load_integration_lineage(integration_lineage_path)
    lineage_errors = validate_integration_lineage(lineage)
    if lineage_errors:
        raise ValueError("invalid integration lineage: " + ",".join(lineage_errors))
    junit = parse_junit(junit_path)
    junit_source = junit["properties"].get("git_commit_sha")
    if junit_source != source_commit_sha:
        raise ValueError(f"JUnit source commit mismatch: {junit_source!r} != {source_commit_sha!r}")
    if junit["properties"].get("paid_api_calls") != "0":
        raise ValueError("JUnit must record paid_api_calls=0")
    if junit["properties"].get("real_world_execution_allowed") != "false":
        raise ValueError("JUnit must record real_world_execution_allowed=false")
    benchmark_paths = [
        root / f"benchmarks/fireagent_bench_v1/cases/{split}.jsonl"
        for split in ("dev", "seed_curated", "challenge")
    ]
    config_paths = sorted((root / "configs/escp").glob("*.yaml")) + [
        root / "configs/ablations/escp_causal_v1.yaml",
        root / "configs/experiments/escp_development_v1.yaml",
        root / "configs/retrieval/hybrid_v2.yaml",
        root / "configs/resources/default_v1.yaml",
    ]
    runtime = load_runtime_config()
    bundle = load_resource_bundle("configs/resources/default_v1.yaml")
    output_root = root / "outputs/escp_integration"
    runtime_artifacts = [
        path for path in output_root.rglob("*")
        if path.is_file() and path.resolve() != junit_path.resolve()
        and path.name not in {
            "development_manifest.json",
            "formal_readiness_report.json",
            "test_summary.json",
            "test_artifact.sha256",
            "current_readiness.json",
            "current_readiness.md",
        }
    ] if output_root.is_dir() else []
    provider_validation_path = output_root / "evaluation/dense_reranker_validation.json"
    provider_validation = json.loads(provider_validation_path.read_text(encoding="utf-8")) if provider_validation_path.is_file() else {}
    full_matrix_path = output_root / "evaluation/causal_ablation_dev_42x300.json"
    smoke_matrix_path = output_root / "evaluation/causal_ablation_smoke.json"
    matrix_path = full_matrix_path if full_matrix_path.is_file() else smoke_matrix_path
    matrix = json.loads(matrix_path.read_text(encoding="utf-8")) if matrix_path.is_file() else {}
    method_index_fingerprints: dict[str, Any] = {}
    for row in matrix.get("rows", []):
        method = str(row.get("method_id") or "") if isinstance(row, dict) else ""
        if method and method not in method_index_fingerprints:
            method_index_fingerprints[method] = row.get("index_fingerprints") or {}
    tests_passed = test_exit_code == 0 and junit["failures"] == 0 and junit["errors"] == 0
    generated_at = datetime.now(timezone.utc).isoformat()
    generator_runtime_sha = git_sha(root)
    tested_commit_sha = source_commit_sha.lower()
    checkout_commit_sha = (checkout_commit_sha or tested_commit_sha).lower()
    target_branch_sha = (target_branch_sha or tested_commit_sha).lower()
    workflow_event = workflow_event or os.environ.get("GITHUB_EVENT_NAME")
    github_head_ref = github_head_ref or os.environ.get("GITHUB_HEAD_REF")
    github_base_ref = github_base_ref or os.environ.get("GITHUB_BASE_REF")
    head_branch_sha = (
        head_branch_sha
        or os.environ.get("GITHUB_HEAD_SHA")
        or (tested_commit_sha if workflow_event != "pull_request" else None)
    )
    base_branch_sha = base_branch_sha or os.environ.get("GITHUB_BASE_SHA")
    if checkout_mode is None:
        if workflow_event == "pull_request":
            checkout_mode = "pull_request_merge"
        elif workflow_event == "workflow_dispatch":
            checkout_mode = "workflow_dispatch"
        else:
            checkout_mode = "branch_head"
    if checkout_mode not in {
        "pull_request_merge",
        "branch_head",
        "workflow_dispatch",
    }:
        raise ValueError("invalid checkout_mode")
    if not _valid_sha(checkout_commit_sha):
        raise ValueError("checkout_commit_sha must be a full Git SHA")
    if checkout_commit_sha != tested_commit_sha:
        raise ValueError("tested_commit_sha must equal checkout_commit_sha")
    if not _valid_sha(target_branch_sha):
        raise ValueError("target_branch_sha must be a full Git SHA")
    if not _valid_sha(head_branch_sha):
        raise ValueError("head_branch_sha must be a full Git SHA")
    if checkout_mode == "pull_request_merge":
        if workflow_event != "pull_request":
            raise ValueError(
                "pull_request_merge requires workflow_event=pull_request"
            )
        if not _valid_sha(base_branch_sha):
            raise ValueError("pull_request_merge requires base_branch_sha")
        if target_branch_sha != str(base_branch_sha).lower():
            raise ValueError(
                "pull_request_merge target_branch_sha must equal base_branch_sha"
            )
        if not github_head_ref or not github_base_ref:
            raise ValueError("pull_request_merge requires GitHub head/base refs")
    elif checkout_mode == "branch_head":
        if workflow_event in {"pull_request", "workflow_dispatch"}:
            raise ValueError("branch_head workflow_event is inconsistent")
        if str(head_branch_sha).lower() != tested_commit_sha:
            raise ValueError("branch_head requires head_branch_sha == tested_commit_sha")
    elif checkout_mode == "workflow_dispatch":
        if workflow_event != "workflow_dispatch":
            raise ValueError(
                "workflow_dispatch checkout requires matching workflow_event"
            )
        if str(head_branch_sha).lower() != tested_commit_sha:
            raise ValueError(
                "workflow_dispatch requires head_branch_sha == tested_commit_sha"
            )
    manifest = {
        "schema_version": "escp-development-manifest-v2",
        "generated_at": generated_at,
        "tested_commit_sha": tested_commit_sha,
        "source_commit_sha": tested_commit_sha,
        "checkout_commit_sha": checkout_commit_sha,
        "head_branch_sha": head_branch_sha.lower() if head_branch_sha else None,
        "base_branch_sha": base_branch_sha.lower() if base_branch_sha else None,
        "checkout_mode": checkout_mode,
        "target_branch_sha_at_run": target_branch_sha,
        "integration_base_sha": lineage["integration_base_sha"],
        "completion_source_sha": lineage["completion_source_sha"],
        "integration_lineage_sha256": integration_lineage_sha256(
            integration_lineage_path
        ),
        "generator_runtime_sha": generator_runtime_sha,
        "repository_state": repository_state,
        "working_tree_dirty": repository_state == "dirty",
        "working_tree_diff_sha256": working_tree_diff_sha256(root) if repository_state == "dirty" else None,
        "ci_run_id": ci_run_id,
        "ci_run_attempt": ci_run_attempt,
        "workflow_name": workflow_name,
        "workflow_event": workflow_event,
        "github_event_name": workflow_event,
        "github_head_ref": github_head_ref or None,
        "github_base_ref": github_base_ref or None,
        "github_head_sha": head_branch_sha.lower() if head_branch_sha else None,
        "github_base_sha": base_branch_sha.lower() if base_branch_sha else None,
        "artifact_generated_after_checkout": bool(artifact_generated_after_checkout),
        "junit": junit,
        "test_exit_code": int(test_exit_code),
        "tests_passed": tests_passed,
        "benchmark_hashes": _file_hashes(root, benchmark_paths),
        "resource_fingerprint": bundle.manifest["resource_bundle_sha256"],
        "config_fingerprints": {
            **_file_hashes(root, config_paths),
            "resolved_runtime": config_fingerprint(runtime),
        },
        "index_fingerprints": {
            "production": {"dense": {"status": "disabled"}, "reranker": {"status": "disabled"}},
            "offline_mock": {
                "dense": (provider_validation.get("mock_dense") or {}).get("index_fingerprint"),
                "provider": (provider_validation.get("mock_dense") or {}).get("provider_fingerprint"),
            },
            "causal_method_indexes": method_index_fingerprints,
        },
        "artifact_hashes": {
            _artifact_label(root, junit_path): junit["artifact_sha256"],
            **_file_hashes(root, runtime_artifacts),
        },
        "paid_api_calls": 0,
        "real_world_execution_allowed": False,
        "formal_eligibility": False,
        "paper_eligible": False,
    }
    summary = {
        "schema_version": "escp-test-summary-v1",
        "tested_commit_sha": tested_commit_sha,
        "source_commit_sha": tested_commit_sha,
        "artifact_sha256": junit["artifact_sha256"],
        "total": junit["total"],
        "passed": junit["total"] - junit["failures"] - junit["errors"] - junit["skipped"],
        "failed": junit["failures"],
        "errors": junit["errors"],
        "skipped": junit["skipped"],
        "exit_code": int(test_exit_code),
        "duration_seconds": junit["duration_seconds"],
    }
    formal = {
        "schema_version": "escp-formal-readiness-v1",
        "tested_commit_sha": tested_commit_sha,
        "source_commit_sha": tested_commit_sha,
        "formal_eligibility": False,
        "paper_eligible": False,
        "tests_passed": tests_passed,
        "blocking_requirements": [
            "expert_annotation_and_adjudication_unavailable",
            "inter_annotator_agreement_unavailable",
            "reviewed_formal_resources_unavailable",
            "external_holdout_not_executed",
            "cross_domain_validation_not_executed",
            "real_dense_reranker_model_not_executed",
            "multi_model_experiments_not_executed",
            "clean_frozen_release_unavailable",
        ],
        "remote_ci_status": "not_executed" if not ci_run_id else "recorded_not_assumed_passed",
        "real_world_execution_allowed": False,
    }
    return manifest, summary, formal


def validate_manifest_traceability(
    manifest: dict[str, Any],
    *,
    junit_path: Path,
    integration_lineage_path: Path | None = None,
    require_clean: bool = False,
) -> list[str]:
    errors = []
    source = str(manifest.get("tested_commit_sha") or "")
    junit = parse_junit(junit_path)
    if junit["properties"].get("git_commit_sha") != source:
        errors.append("junit_source_commit_mismatch")
    if junit["artifact_sha256"] != (manifest.get("junit") or {}).get("artifact_sha256"):
        errors.append("junit_hash_mismatch")
    if not manifest.get("artifact_generated_after_checkout"):
        errors.append("artifact_not_recorded_after_checkout")
    if manifest.get("real_world_execution_allowed") is not False:
        errors.append("real_world_execution_not_false")
    if manifest.get("formal_eligibility") is not False:
        errors.append("formal_eligibility_not_false")
    if manifest.get("paper_eligible") is not False:
        errors.append("paper_eligibility_not_false")
    if manifest.get("paid_api_calls") != 0:
        errors.append("paid_api_calls_not_zero")
    if junit["properties"].get("paid_api_calls") != "0":
        errors.append("junit_paid_api_calls_not_zero")
    if junit["properties"].get("real_world_execution_allowed") != "false":
        errors.append("junit_real_world_execution_not_false")
    if manifest.get("working_tree_dirty") and not manifest.get("working_tree_diff_sha256"):
        errors.append("dirty_tree_fingerprint_missing")
    if require_clean and (
        manifest.get("repository_state") != "clean"
        or manifest.get("working_tree_dirty") is not False
    ):
        errors.append("repository_state_not_clean")
    for key in (
        "tested_commit_sha",
        "source_commit_sha",
        "checkout_commit_sha",
        "target_branch_sha_at_run",
        "integration_base_sha",
        "completion_source_sha",
        "generator_runtime_sha",
    ):
        value = str(manifest.get(key) or "")
        if not _valid_sha(value):
            errors.append(f"{key}_invalid")
    if manifest.get("source_commit_sha") != source:
        errors.append("source_tested_commit_mismatch")
    if manifest.get("checkout_commit_sha") != source:
        errors.append("checkout_tested_commit_mismatch")
    checkout_mode = manifest.get("checkout_mode")
    if checkout_mode not in {
        "pull_request_merge",
        "branch_head",
        "workflow_dispatch",
    }:
        errors.append("checkout_mode_invalid")
    head_sha = str(manifest.get("head_branch_sha") or "")
    base_sha = str(manifest.get("base_branch_sha") or "")
    target_sha = str(manifest.get("target_branch_sha_at_run") or "")
    if not _valid_sha(head_sha):
        errors.append("head_branch_sha_invalid")
    if checkout_mode == "pull_request_merge":
        if manifest.get("workflow_event") != "pull_request":
            errors.append("pull_request_workflow_event_mismatch")
        if not _valid_sha(base_sha):
            errors.append("base_branch_sha_invalid")
        if target_sha != base_sha:
            errors.append("pull_request_target_base_mismatch")
        if not manifest.get("github_head_ref"):
            errors.append("github_head_ref_missing")
        if not manifest.get("github_base_ref"):
            errors.append("github_base_ref_missing")
    elif checkout_mode == "branch_head":
        if manifest.get("workflow_event") in {"pull_request", "workflow_dispatch"}:
            errors.append("branch_head_workflow_event_mismatch")
        if head_sha != source:
            errors.append("branch_head_sha_mismatch")
    elif checkout_mode == "workflow_dispatch":
        if manifest.get("workflow_event") != "workflow_dispatch":
            errors.append("workflow_dispatch_event_mismatch")
        if head_sha != source:
            errors.append("workflow_dispatch_head_sha_mismatch")
    junit_properties = junit.get("properties") or {}
    junit_mode = junit_properties.get("git_checkout_mode")
    if manifest.get("workflow_event"):
        if junit_mode != checkout_mode:
            errors.append("junit_checkout_mode_mismatch")
        if junit_properties.get("git_head_branch_sha") != head_sha:
            errors.append("junit_head_branch_sha_mismatch")
        if junit_properties.get("git_base_branch_sha", "") != base_sha:
            errors.append("junit_base_branch_sha_mismatch")
        if junit_properties.get("github_event_name") != str(
            manifest.get("github_event_name") or ""
        ):
            errors.append("junit_github_event_mismatch")
        if junit_properties.get("github_head_ref") != str(
            manifest.get("github_head_ref") or ""
        ):
            errors.append("junit_github_head_ref_mismatch")
        if junit_properties.get("github_base_ref") != str(
            manifest.get("github_base_ref") or ""
        ):
            errors.append("junit_github_base_ref_mismatch")
    lineage_path = integration_lineage_path
    if lineage_path is not None:
        try:
            lineage = load_integration_lineage(lineage_path)
            errors.extend(validate_integration_lineage(lineage))
            if manifest.get("integration_lineage_sha256") != integration_lineage_sha256(lineage_path):
                errors.append("integration_lineage_hash_mismatch")
            if manifest.get("integration_base_sha") != lineage.get("integration_base_sha"):
                errors.append("integration_base_sha_mismatch")
            if manifest.get("completion_source_sha") != lineage.get("completion_source_sha"):
                errors.append("completion_source_sha_mismatch")
        except (OSError, ValueError, json.JSONDecodeError):
            errors.append("integration_lineage_load_failed")
    elif len(str(manifest.get("integration_lineage_sha256") or "")) != 64:
        errors.append("integration_lineage_hash_invalid")
    return errors


__all__ = [
    "build_manifest", "git_ref_sha", "parse_junit", "sha256_file", "validate_manifest_traceability",
    "working_tree_diff_sha256",
]
