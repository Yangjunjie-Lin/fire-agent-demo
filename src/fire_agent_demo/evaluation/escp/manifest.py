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

from fire_agent_demo.config import config_fingerprint, load_runtime_config
from fire_agent_demo.resources.loader import load_resource_bundle


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
    source_develop_sha: str | None = None,
    completion_source_sha: str | None = None,
    integration_head_sha: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    if repository_state not in {"clean", "dirty", "unknown"}:
        raise ValueError("repository_state must be clean, dirty, or unknown")
    if len(source_commit_sha) != 40 or any(item not in "0123456789abcdefABCDEF" for item in source_commit_sha):
        raise ValueError("source_commit_sha must be a full 40-character Git SHA")
    junit = parse_junit(junit_path)
    junit_source = junit["properties"].get("git_commit_sha")
    if junit_source != source_commit_sha:
        raise ValueError(f"JUnit source commit mismatch: {junit_source!r} != {source_commit_sha!r}")
    if junit["properties"].get("paid_api_calls") != "0":
        raise ValueError("JUnit must record paid_api_calls=0")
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
        and path.name not in {"development_manifest.json", "formal_readiness_report.json"}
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
    source_develop_sha = source_develop_sha or git_ref_sha(root, "origin/develop")
    completion_source_sha = completion_source_sha or git_ref_sha(
        root, "origin/codex/escp-completion"
    )
    integration_head_sha = integration_head_sha or git_sha(root)
    manifest = {
        "schema_version": "escp-development-manifest-v1",
        "generated_at": generated_at,
        "source_develop_sha": source_develop_sha,
        "completion_source_sha": completion_source_sha,
        "integration_head_sha": integration_head_sha,
        "source_commit_sha": source_commit_sha.lower(),
        "generator_runtime_sha": git_sha(root),
        "repository_state": repository_state,
        "working_tree_dirty": repository_state == "dirty",
        "working_tree_diff_sha256": working_tree_diff_sha256(root) if repository_state == "dirty" else None,
        "ci_run_id": ci_run_id,
        "ci_run_attempt": ci_run_attempt,
        "workflow_name": workflow_name,
        "workflow_event": workflow_event,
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
        "source_commit_sha": source_commit_sha.lower(),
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
        "source_commit_sha": source_commit_sha.lower(),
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


def validate_manifest_traceability(manifest: dict[str, Any], *, junit_path: Path) -> list[str]:
    errors = []
    source = str(manifest.get("source_commit_sha") or "")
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
    if manifest.get("working_tree_dirty") and not manifest.get("working_tree_diff_sha256"):
        errors.append("dirty_tree_fingerprint_missing")
    for key in (
        "source_develop_sha",
        "completion_source_sha",
        "integration_head_sha",
    ):
        value = str(manifest.get(key) or "")
        if len(value) != 40:
            errors.append(f"{key}_missing")
    return errors


__all__ = [
    "build_manifest", "git_ref_sha", "parse_junit", "sha256_file", "validate_manifest_traceability",
    "working_tree_diff_sha256",
]
