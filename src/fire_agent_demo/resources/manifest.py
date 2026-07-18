"""Build fireagent-resource-manifest-v1 payloads."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fire_agent_demo.resources.fingerprint import (
    fingerprint_corpus,
    fingerprint_files,
    fingerprint_records,
    fingerprint_resource_bundle,
    normalize_relative_path,
    sha256_text,
    stable_json_dumps,
)
from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_retriever import get_chunk_id, get_triple_id
from fire_agent_demo.runtime.stages.context.evidence.knowledge.rule_matcher import get_record_id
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
    evidence_file_sha = (
        {evidence_rel: file_sha256[evidence_rel]}
        if evidence_rel is not None and evidence_rel in file_sha256
        else {}
    )
    triple_file_sha = (
        {triple_rel: file_sha256[triple_rel]}
        if triple_rel is not None and triple_rel in file_sha256
        else {}
    )
    knowledge_file_sha = {**evidence_file_sha, **triple_file_sha}
    evidence_corpus_sha = fingerprint_corpus(evidence_file_sha)
    triple_corpus_sha = fingerprint_corpus(triple_file_sha)
    knowledge_corpus_sha = sha256_text(
        stable_json_dumps(
            {
                "evidence_corpus_sha256": evidence_corpus_sha,
                "triple_corpus_sha256": triple_corpus_sha,
            }
        )
    )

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
            "evidence_corpus_sha256": evidence_corpus_sha,
            "triple_corpus_sha256": triple_corpus_sha,
            "corpus_sha256": knowledge_corpus_sha,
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


def _manifest_resource_snapshot(manifest: dict[str, Any]) -> dict[str, Any]:
    rule_layer = dict(manifest.get("rule_layer") or {})
    knowledge_layer = dict(manifest.get("knowledge_layer") or {})
    evidence_sha = knowledge_layer.get("evidence_corpus_sha256") or knowledge_layer.get(
        "corpus_sha256"
    )
    triple_sha = knowledge_layer.get("triple_corpus_sha256") or knowledge_layer.get(
        "corpus_sha256"
    )
    return {
        "bundle_id": manifest.get("bundle_id"),
        "bundle_sha256": manifest.get("resource_bundle_sha256"),
        "bundle_config_sha256": manifest.get("bundle_config_sha256"),
        "rule_corpus_sha256": rule_layer.get("corpus_sha256"),
        "evidence_corpus_sha256": evidence_sha,
        "triple_corpus_sha256": triple_sha,
        "review_counts": dict(manifest.get("review_counts") or {}),
        "actual_review_status": manifest.get("actual_review_status"),
    }


def build_effective_resource_manifest_from_bundle(
    *,
    parent_manifest: dict[str, Any],
    filtered_bundle: LoadedResourceBundle,
    ablation: Any,
) -> dict[str, Any]:
    """Build effective manifest metadata from the filtered in-memory bundle."""
    effective_core = build_resource_manifest(filtered_bundle)
    source_resource = _manifest_resource_snapshot(parent_manifest)

    rule_corpus_sha = fingerprint_records(
        filtered_bundle.rule_records,
        id_getter=lambda record, index: get_record_id(record, "rule", index),
    )
    evidence_corpus_sha = fingerprint_records(
        filtered_bundle.evidence_chunks,
        id_getter=lambda record, index: str(record.get("_chunk_id") or get_chunk_id(record)),
    )
    triple_corpus_sha = fingerprint_records(
        filtered_bundle.kg_triples,
        id_getter=lambda record, index: str(record.get("_triple_id") or get_triple_id(record)),
    )
    knowledge_corpus_sha = sha256_text(
        stable_json_dumps(
            {
                "evidence_corpus_sha256": evidence_corpus_sha,
                "triple_corpus_sha256": triple_corpus_sha,
            }
        )
    )

    rule_layer = dict(effective_core.get("rule_layer") or {})
    knowledge_layer = dict(effective_core.get("knowledge_layer") or {})
    rule_layer["record_count"] = ablation.effective_rule_count
    rule_layer["corpus_sha256"] = rule_corpus_sha
    rule_layer["effective_record_ids_sha256"] = rule_corpus_sha
    rule_layer["source_file_sha256"] = dict(parent_manifest.get("rule_layer", {}).get("file_sha256") or {})

    knowledge_layer["evidence_chunk_count"] = ablation.effective_evidence_chunk_count
    knowledge_layer["triple_count"] = ablation.effective_triple_count
    knowledge_layer["evidence_corpus_sha256"] = evidence_corpus_sha
    knowledge_layer["triple_corpus_sha256"] = triple_corpus_sha
    knowledge_layer["corpus_sha256"] = knowledge_corpus_sha
    knowledge_layer["source_file_sha256"] = dict(
        parent_manifest.get("knowledge_layer", {}).get("file_sha256") or {}
    )

    effective = dict(effective_core)
    effective["rule_layer"] = rule_layer
    effective["knowledge_layer"] = knowledge_layer
    effective_resource = _manifest_resource_snapshot(effective)
    effective["source_resource"] = source_resource
    effective["effective_resource"] = effective_resource
    effective["parent_resource_bundle_id"] = ablation.parent_resource_bundle_id
    effective["parent_resource_bundle_sha256"] = ablation.parent_resource_bundle_sha256
    effective["effective_resource_bundle_id"] = ablation.effective_resource_bundle_id
    effective["effective_resource_bundle_sha256"] = ablation.effective_resource_bundle_sha256
    effective["resource_ablation_id"] = ablation.resource_ablation_id
    effective["disabled_resources"] = sorted(set(ablation.disabled_resources))
    effective["effective_rule_count"] = ablation.effective_rule_count
    effective["effective_evidence_chunk_count"] = ablation.effective_evidence_chunk_count
    effective["effective_triple_count"] = ablation.effective_triple_count
    effective["dynamic_snapshot_suppressed"] = bool(ablation.suppress_dynamic_snapshots)
    effective["bundle_id"] = ablation.effective_resource_bundle_id
    effective["resource_bundle_sha256"] = ablation.effective_resource_bundle_sha256

    if not ablation.is_ablation:
        effective["resource_formal_eligible"] = bool(
            parent_manifest.get("formal_resource_eligible")
        )
        effective["formal_ineligibility_reasons"] = []
    else:
        parent_eligible = bool(parent_manifest.get("formal_resource_eligible"))
        actual_status = str(parent_manifest.get("actual_review_status") or "")
        reasons: list[str] = []
        if not parent_eligible:
            reasons.append("parent_not_formal_resource_eligible")
        if actual_status != "approved_only":
            reasons.append("parent_actual_review_status_not_approved_only")
        resource_eligible = parent_eligible and actual_status == "approved_only"
        effective["resource_formal_eligible"] = resource_eligible
        effective["formal_ineligibility_reasons"] = reasons

    effective["formal_resource_eligible"] = effective["resource_formal_eligible"]
    effective["real_world_execution_allowed"] = False
    return effective
