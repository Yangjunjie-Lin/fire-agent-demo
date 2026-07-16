"""FireAgent Resource Bundle models."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RuleLayerConfig:
    enabled: bool
    directory: str
    stable_rules_file: str
    safety_constraints_file: str
    sop_templates_file: str
    top_k: int


@dataclass(frozen=True)
class KnowledgeLayerConfig:
    enabled: bool
    directory: str
    evidence_file_candidates: tuple[str, ...]
    triple_file_candidates: tuple[str, ...]
    top_k: int
    require_triples: bool = False


@dataclass(frozen=True)
class DynamicLayerConfig:
    enabled: bool
    default_backend: str
    allow_case_snapshot: bool
    allow_cli_snapshot: bool
    allow_default_mock: bool


@dataclass(frozen=True)
class CacheConfig:
    preload_at_experiment_start: bool
    immutable_during_run: bool
    verify_fingerprint_before_run: bool


@dataclass(frozen=True)
class SafetyConfig:
    real_world_execution_allowed: bool
    allow_runtime_asset_mutation: bool
    allow_unreviewed_assets: bool


@dataclass(frozen=True)
class ResourceBundleConfig:
    schema_version: str
    bundle_id: str
    description: str
    rule_layer: RuleLayerConfig
    knowledge_layer: KnowledgeLayerConfig
    dynamic_layer: DynamicLayerConfig
    cache: CacheConfig
    safety: SafetyConfig
    source_path: Path | None = None


@dataclass(frozen=True)
class ResourceBundleManifest:
    schema_version: str
    bundle_id: str
    bundle_config_sha256: str
    resource_bundle_sha256: str
    rule_layer: dict[str, Any]
    knowledge_layer: dict[str, Any]
    dynamic_layer: dict[str, Any]
    review_status: str
    real_world_execution_allowed: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "bundle_id": self.bundle_id,
            "bundle_config_sha256": self.bundle_config_sha256,
            "resource_bundle_sha256": self.resource_bundle_sha256,
            "rule_layer": dict(self.rule_layer),
            "knowledge_layer": dict(self.knowledge_layer),
            "dynamic_layer": dict(self.dynamic_layer),
            "review_status": self.review_status,
            "real_world_execution_allowed": self.real_world_execution_allowed,
        }


@dataclass
class LoadedResourceBundle:
    config: ResourceBundleConfig
    rule_records: list[dict[str, Any]]
    evidence_chunks: list[dict[str, Any]]
    kg_triples: list[dict[str, Any]]
    manifest: dict[str, Any]
    load_metrics: dict[str, Any]
    repo_root: Path
    rule_directory: Path
    knowledge_directory: Path
    evidence_file: Path | None = None
    triple_file: Path | None = None
    rule_files: tuple[Path, ...] = ()
    validation_report: dict[str, Any] = field(default_factory=dict)
    candidate_diagnostics: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
