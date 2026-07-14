"""Experiment manifest and environment.json writers."""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path
from typing import Any

from fire_agent_demo.paths import PROJECT_ROOT


def _layer_file_sha(layer: dict[str, Any], *, key: str) -> str | None:
    rel = layer.get(key)
    file_sha = layer.get("file_sha256") or {}
    if isinstance(rel, str) and isinstance(file_sha, dict):
        return file_sha.get(rel)
    return layer.get("corpus_sha256")


def _formal_eligibility_evidence_complete(evidence: dict[str, Any] | None) -> bool:
    if not isinstance(evidence, dict):
        return False
    required_keys = (
        "formal_mode",
        "parent_formal_gate_passed",
        "pre_execution_effective_contract_passed",
        "post_execution_integrity_passed",
        "effective_experiment_contract_passed",
        "effective_manifest_validation_passed",
        "performance_integrity_passed",
        "resource_mutation_detected",
        "formal_case_failure_count",
        "git_clean_at_start",
        "behind_main",
    )
    for key in required_keys:
        if key not in evidence:
            return False
    if evidence.get("formal_mode") is not True:
        return False
    if evidence.get("parent_formal_gate_passed") is not True:
        return False
    if evidence.get("pre_execution_effective_contract_passed") is not True:
        return False
    if evidence.get("post_execution_integrity_passed") is not True:
        return False
    if evidence.get("effective_experiment_contract_passed") is not True:
        return False
    if evidence.get("effective_manifest_validation_passed") is not True:
        return False
    if evidence.get("performance_integrity_passed") is not True:
        return False
    if evidence.get("resource_mutation_detected") is not False:
        return False
    if int(evidence.get("formal_case_failure_count") or 0) != 0:
        return False
    if evidence.get("git_clean_at_start") is not True:
        return False
    if evidence.get("behind_main") != 0:
        return False
    return True


def git_head(repo_root: Path | None = None) -> str:
    root = repo_root or PROJECT_ROOT
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, text=True
        ).strip()
    except Exception:
        return "unknown"


def git_branch(repo_root: Path | None = None) -> str:
    root = repo_root or PROJECT_ROOT
    try:
        return subprocess.check_output(
            ["git", "branch", "--show-current"], cwd=root, text=True
        ).strip() or "unknown"
    except Exception:
        return "unknown"


def git_clean_at_start(repo_root: Path | None = None) -> bool:
    """Return True only when ``git status --porcelain`` is empty."""
    root = repo_root or PROJECT_ROOT
    try:
        out = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=root, text=True
        )
        return len(out.strip()) == 0
    except Exception:
        return False


def _package_versions(names: list[str]) -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in names:
        try:
            versions[name] = metadata.version(name)
        except Exception:
            versions[name] = None
    return versions


def build_environment_json(
    *,
    workers: int,
    random_seed: int | None,
    api_provider: str | None = None,
    api_model: str | None = None,
) -> dict[str, Any]:
    mem_gb: float | None = None
    try:
        import psutil  # type: ignore

        mem_gb = round(psutil.virtual_memory().total / (1024**3), 2)
    except Exception:
        mem_gb = None

    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python": sys.version.split()[0],
        "python_implementation": platform.python_implementation(),
        "os": platform.system(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "worker_count": int(workers),
        "available_memory_gb": mem_gb,
        "package_versions": _package_versions(
            ["jsonschema", "PyYAML", "openai", "httpx", "pytest"]
        ),
        "api_provider": api_provider,
        "api_model": api_model,
        "random_seed": random_seed,
        # Never record secrets.
        "secrets_recorded": False,
    }


def build_experiment_manifest(
    *,
    experiment_id: str,
    run_id: str,
    dataset_path: str,
    dataset_sha256: str,
    split: str,
    case_count: int,
    resource_manifest: dict[str, Any],
    runtime_config_id: str,
    runtime_config_sha256: str,
    method: str,
    input_llm_mode: str,
    agent_llm_mode: str,
    provider_llm_call_count: int,
    mock_llm_call_count: int,
    experiment_type: str = "resource_benchmark",
    resource_ablation_id: str | None = None,
    disabled_resources: list[str] | None = None,
    shard_count: int = 1,
    shard_index: int = 0,
    shard_case_count: int | None = None,
    formal_eligible: bool = False,
    formal_eligible_set_by: str | None = None,
    git_clean: bool | None = None,
    parent_resource_bundle_id: str | None = None,
    parent_resource_bundle_sha256: str | None = None,
    effective_resource_bundle_id: str | None = None,
    effective_resource_bundle_sha256: str | None = None,
    effective_rule_count: int | None = None,
    effective_evidence_chunk_count: int | None = None,
    effective_triple_count: int | None = None,
    resource_bundle_sha256_start: str | None = None,
    resource_bundle_sha256_end: str | None = None,
    resource_mutation_detected: bool = False,
    warmup_cases: int | None = None,
    repetitions: int | None = None,
    formal_execution_count: int | None = None,
    unique_case_count: int | None = None,
    experiment_status: str | None = None,
    execution_class: str | None = None,
    formal_mode: bool | None = None,
    resource_formal_eligible: bool | None = None,
    experiment_formal_eligible: bool | None = None,
    effective_experiment_contract_passed: bool | None = None,
    pre_execution_effective_contract_passed: bool | None = None,
    post_execution_integrity_passed: bool | None = None,
    formal_eligibility_evidence: dict[str, Any] | None = None,
    formal_ineligibility_reasons: list[str] | None = None,
    performance_integrity_passed: bool | None = None,
) -> dict[str, Any]:
    ineligibility = list(formal_ineligibility_reasons or [])
    # formal_eligible may only become true via FormalGate + post-run integrity.
    if formal_eligible is True:
        if not formal_eligible_set_by:
            formal_eligible = False
            ineligibility.append("missing_formal_eligible_provenance")
        elif not _formal_eligibility_evidence_complete(formal_eligibility_evidence):
            formal_eligible = False
            ineligibility.append("incomplete_formal_eligibility_evidence")
        elif experiment_formal_eligible is not True:
            formal_eligible = False
            ineligibility.append("experiment_formal_eligible_mismatch")
        elif formal_mode is not True:
            formal_eligible = False
            ineligibility.append("formal_mode_not_true")
        elif performance_integrity_passed is not True:
            formal_eligible = False
            ineligibility.append("performance_integrity_failed")
    else:
        formal_eligible = False
    if experiment_formal_eligible is None:
        experiment_formal_eligible = formal_eligible
    elif experiment_formal_eligible != formal_eligible:
        experiment_formal_eligible = formal_eligible
        if "experiment_formal_eligible_mismatch" not in ineligibility:
            ineligibility.append("experiment_formal_eligible_mismatch")

    is_ablation = experiment_type == "resource_ablation"
    parent_sha = resource_manifest.get("resource_bundle_sha256")
    effective_id = effective_resource_bundle_id or resource_manifest.get("bundle_id")
    effective_sha = (
        effective_resource_bundle_sha256
        if effective_resource_bundle_sha256 is not None
        else parent_sha
    )
    manifest: dict[str, Any] = {
        "schema_version": "fireagent-experiment-manifest-v1",
        "experiment_id": experiment_id,
        "run_id": run_id,
        "experiment_type": experiment_type,
        "source_commit_sha": git_head(),
        "branch": git_branch(),
        "git_clean_at_start": bool(git_clean_at_start() if git_clean is None else git_clean),
        "dataset_path": dataset_path,
        "dataset_sha256": dataset_sha256,
        "split": split,
        "case_count": int(case_count),
        "resource_bundle_id": resource_manifest.get("bundle_id"),
        "resource_bundle_sha256": effective_sha,
        "parent_resource_bundle_id": parent_resource_bundle_id,
        "parent_resource_bundle_sha256": parent_resource_bundle_sha256,
        "effective_resource_bundle_id": effective_id,
        "effective_resource_bundle_sha256": effective_sha,
        "rule_corpus_sha256": (resource_manifest.get("rule_layer") or {}).get(
            "corpus_sha256"
        ),
        "evidence_corpus_sha256": (resource_manifest.get("knowledge_layer") or {}).get(
            "evidence_corpus_sha256"
        )
        or _layer_file_sha(resource_manifest.get("knowledge_layer") or {}, key="evidence_file"),
        "kg_triples_sha256": (resource_manifest.get("knowledge_layer") or {}).get(
            "triple_corpus_sha256"
        )
        or _layer_file_sha(resource_manifest.get("knowledge_layer") or {}, key="triple_file"),
        "runtime_config_id": runtime_config_id,
        "runtime_config_sha256": runtime_config_sha256,
        "method": method,
        "input_llm_mode": input_llm_mode,
        "agent_llm_mode": agent_llm_mode,
        "provider_llm_call_count": int(provider_llm_call_count),
        "mock_llm_call_count": int(mock_llm_call_count),
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "formal_eligible": bool(formal_eligible),
        "resource_mutation_detected": bool(resource_mutation_detected),
        "shard_count": int(shard_count),
        "shard_index": int(shard_index),
        "shard_case_count": int(
            shard_case_count if shard_case_count is not None else case_count
        ),
    }
    if formal_eligible_set_by is not None:
        manifest["formal_eligible_set_by"] = formal_eligible_set_by
    if experiment_status is not None:
        manifest["experiment_status"] = experiment_status
    if execution_class is not None:
        manifest["execution_class"] = execution_class
    if formal_mode is not None:
        manifest["formal_mode"] = bool(formal_mode)
    if resource_formal_eligible is not None:
        manifest["resource_formal_eligible"] = bool(resource_formal_eligible)
    if experiment_formal_eligible is not None:
        manifest["experiment_formal_eligible"] = bool(experiment_formal_eligible)
    if effective_experiment_contract_passed is not None:
        manifest["effective_experiment_contract_passed"] = bool(
            effective_experiment_contract_passed
        )
    if pre_execution_effective_contract_passed is not None:
        manifest["pre_execution_effective_contract_passed"] = bool(
            pre_execution_effective_contract_passed
        )
    if post_execution_integrity_passed is not None:
        manifest["post_execution_integrity_passed"] = bool(
            post_execution_integrity_passed
        )
    if performance_integrity_passed is not None:
        manifest["performance_integrity_passed"] = bool(performance_integrity_passed)
    if formal_eligibility_evidence is not None:
        manifest["formal_eligibility_evidence"] = dict(formal_eligibility_evidence)
    if ineligibility:
        manifest["formal_ineligibility_reasons"] = ineligibility
    elif formal_ineligibility_reasons is not None:
        manifest["formal_ineligibility_reasons"] = list(formal_ineligibility_reasons)
    if resource_bundle_sha256_start is not None:
        manifest["resource_bundle_sha256_start"] = resource_bundle_sha256_start
    if resource_bundle_sha256_end is not None:
        manifest["resource_bundle_sha256_end"] = resource_bundle_sha256_end
    if warmup_cases is not None:
        manifest["warmup_cases"] = int(warmup_cases)
    if repetitions is not None:
        manifest["repetitions"] = int(repetitions)
    if formal_execution_count is not None:
        manifest["formal_execution_count"] = int(formal_execution_count)
    if unique_case_count is not None:
        manifest["unique_case_count"] = int(unique_case_count)
    if effective_rule_count is not None:
        manifest["effective_rule_count"] = int(effective_rule_count)
    if effective_evidence_chunk_count is not None:
        manifest["effective_evidence_chunk_count"] = int(effective_evidence_chunk_count)
    if effective_triple_count is not None:
        manifest["effective_triple_count"] = int(effective_triple_count)
    if is_ablation or resource_ablation_id or disabled_resources:
        manifest["resource_ablation_id"] = resource_ablation_id
        manifest["disabled_resources"] = list(disabled_resources or [])
        manifest["reexecution"] = True
        manifest["causal_module_claim"] = False
    return manifest


def write_registry_artifacts(
    run_dir: Path,
    *,
    manifest: dict[str, Any],
    environment: dict[str, Any],
    resource_manifest: dict[str, Any],
    parent_resource_manifest: dict[str, Any] | None = None,
    effective_resource_manifest: dict[str, Any] | None = None,
) -> None:
    from fire_agent_demo.evaluation.resource_experiments.checkpointing import (
        atomic_write_json,
    )

    effective = effective_resource_manifest or resource_manifest
    atomic_write_json(run_dir / "experiment_manifest.json", manifest)
    atomic_write_json(run_dir / "environment.json", environment)
    # Canonical resource_manifest.json is the effective (executed) view.
    atomic_write_json(run_dir / "resource_manifest.json", effective)
    if parent_resource_manifest is not None:
        atomic_write_json(
            run_dir / "parent_resource_manifest.json", parent_resource_manifest
        )
    if effective_resource_manifest is not None:
        atomic_write_json(
            run_dir / "effective_resource_manifest.json", effective_resource_manifest
        )
