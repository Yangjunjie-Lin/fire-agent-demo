"""Build fireagent-resource-manifest-v1 payloads."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fire_agent_demo.resources.fingerprint import (
    fingerprint_corpus,
    fingerprint_files,
    fingerprint_resource_bundle,
    normalize_relative_path,
)
from fire_agent_demo.resources.models import LoadedResourceBundle, ResourceBundleConfig
from fire_agent_demo.resources.validation import (
    actual_review_status_from_counts,
    compute_review_counts,
    formal_resource_eligible,
    merge_review_counts,
)


def _config_payload(config: ResourceBundleConfig) -> dict[str, Any]:
    return {
        "schema_version": config.schema_version,
        "bundle_id": config.bundle_id,
        "description": config.description,
        "rule_layer": {
            "enabled": config.rule_layer.enabled,
            "directory": config.rule_layer.directory.replace("\\", "/"),
            "stable_rules_file": config.rule_layer.stable_rules_file,
            "safety_constraints_file": config.rule_layer.safety_constraints_file,
            "sop_templates_file": config.rule_layer.sop_templates_file,
            "top_k": config.rule_layer.top_k,
        },
        "knowledge_layer": {
            "enabled": config.knowledge_layer.enabled,
            "directory": config.knowledge_layer.directory.replace("\\", "/"),
            "evidence_file_candidates": list(
                config.knowledge_layer.evidence_file_candidates
            ),
            "triple_file_candidates": list(
                config.knowledge_layer.triple_file_candidates
            ),
            "top_k": config.knowledge_layer.top_k,
            "require_triples": config.knowledge_layer.require_triples,
        },
        "dynamic_layer": {
            "enabled": config.dynamic_layer.enabled,
            "default_backend": config.dynamic_layer.default_backend,
            "allow_case_snapshot": config.dynamic_layer.allow_case_snapshot,
            "allow_cli_snapshot": config.dynamic_layer.allow_cli_snapshot,
            "allow_default_mock": config.dynamic_layer.allow_default_mock,
        },
        "cache": {
            "preload_at_experiment_start": config.cache.preload_at_experiment_start,
            "immutable_during_run": config.cache.immutable_during_run,
            "verify_fingerprint_before_run": config.cache.verify_fingerprint_before_run,
        },
        "safety": {
            "real_world_execution_allowed": config.safety.real_world_execution_allowed,
            "allow_runtime_asset_mutation": config.safety.allow_runtime_asset_mutation,
            "allow_unreviewed_assets": config.safety.allow_unreviewed_assets,
        },
    }


def _relative(path: Path, repo_root: Path) -> str:
    return normalize_relative_path(path, repo_root=repo_root)


def build_resource_manifest(bundle: LoadedResourceBundle) -> dict[str, Any]:
    """Build a fireagent-resource-manifest-v1 dict for a loaded bundle."""

    config = bundle.config
    repo_root = bundle.repo_root
    file_map: dict[str, Path] = {}

    for path in bundle.rule_files:
        if path.is_file():
            file_map[_relative(path, repo_root)] = path
    if bundle.evidence_file is not None and bundle.evidence_file.is_file():
        file_map[_relative(bundle.evidence_file, repo_root)] = bundle.evidence_file
    if bundle.triple_file is not None and bundle.triple_file.is_file():
        file_map[_relative(bundle.triple_file, repo_root)] = bundle.triple_file

    file_sha256 = fingerprint_files(file_map)
    config_payload = _config_payload(config)
    config_sha, bundle_sha = fingerprint_resource_bundle(
        config_payload=config_payload,
        file_sha256=file_sha256,
    )

    rule_rel_files = sorted(
        _relative(path, repo_root)
        for path in bundle.rule_files
        if path.is_file()
    )
    rule_file_sha = {
        key: file_sha256[key] for key in rule_rel_files if key in file_sha256
    }

    evidence_rel = (
        _relative(bundle.evidence_file, repo_root)
        if bundle.evidence_file is not None and bundle.evidence_file.is_file()
        else None
    )
    triple_rel = (
        _relative(bundle.triple_file, repo_root)
        if bundle.triple_file is not None and bundle.triple_file.is_file()
        else None
    )
    knowledge_file_sha = {
        key: file_sha256[key]
        for key in (evidence_rel, triple_rel)
        if key is not None and key in file_sha256
    }

    rule_review_counts = compute_review_counts(bundle.rule_records)
    evidence_review_counts = compute_review_counts(bundle.evidence_chunks)
    triple_review_counts = compute_review_counts(bundle.kg_triples)
    review_counts = merge_review_counts(
        rule_review_counts,
        evidence_review_counts,
        triple_review_counts,
    )
    all_records = [
        *bundle.rule_records,
        *bundle.evidence_chunks,
        *bundle.kg_triples,
    ]
    actual_review_status = actual_review_status_from_counts(review_counts)
    review_policy = (
        "allow_unreviewed"
        if config.safety.allow_unreviewed_assets
        else "approved_only"
    )
    validation_errors = (
        list((bundle.validation_report or {}).get("errors") or [])
        if bundle.validation_report
        else []
    )
    required_layers_valid = not validation_errors
    if config.rule_layer.enabled and not bundle.rule_records:
        required_layers_valid = False
    if config.knowledge_layer.enabled and not bundle.evidence_chunks:
        required_layers_valid = False
    if (
        config.knowledge_layer.enabled
        and config.knowledge_layer.require_triples
        and not bundle.kg_triples
    ):
        required_layers_valid = False
    eligible = formal_resource_eligible(
        allow_unreviewed_assets=config.safety.allow_unreviewed_assets,
        records=all_records,
        require_triples=config.knowledge_layer.require_triples,
        actual_review_status=actual_review_status,
        required_layers_valid=required_layers_valid,
    )

    return {
        "schema_version": "fireagent-resource-manifest-v1",
        "bundle_id": config.bundle_id,
        "bundle_config_sha256": config_sha,
        "resource_bundle_sha256": bundle_sha,
        "rule_layer": {
            "directory": config.rule_layer.directory.replace("\\", "/"),
            "files": rule_rel_files,
            "file_sha256": rule_file_sha,
            "record_count": len(bundle.rule_records),
            "corpus_sha256": fingerprint_corpus(rule_file_sha),
            "review_counts": rule_review_counts,
        },
        "knowledge_layer": {
            "directory": config.knowledge_layer.directory.replace("\\", "/"),
            "evidence_file": evidence_rel,
            "triple_file": triple_rel,
            "file_sha256": knowledge_file_sha,
            "evidence_chunk_count": len(bundle.evidence_chunks),
            "triple_count": len(bundle.kg_triples),
            "corpus_sha256": fingerprint_corpus(knowledge_file_sha),
            "evidence_review_counts": evidence_review_counts,
            "triple_review_counts": triple_review_counts,
        },
        "dynamic_layer": {
            "default_backend": config.dynamic_layer.default_backend,
        },
        "actual_review_status": actual_review_status,
        "review_policy": review_policy,
        "review_status": actual_review_status,
        "formal_resource_eligible": eligible,
        "review_counts": review_counts,
        "real_world_execution_allowed": config.safety.real_world_execution_allowed,
    }
