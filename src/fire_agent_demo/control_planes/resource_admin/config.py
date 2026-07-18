"""Configuration loading for the offline resource control plane."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from fire_agent_demo.shared.paths import PROJECT_ROOT

DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "resource_admin" / "default_v1.yaml"


@dataclass(frozen=True)
class IndexConfig:
    database_path: str = "outputs/resource_admin/index/resource_admin.sqlite3"
    rebuild_by_default: bool = False
    verify_source_fingerprints: bool = True
    deterministic_ordering: bool = True


@dataclass(frozen=True)
class SourceConfig:
    resource_bundle_configs: tuple[str, ...] = ("configs/resources/*.yaml",)
    rule_roots: tuple[str, ...] = ("data/processed/4A_cag_rules",)
    knowledge_roots: tuple[str, ...] = ("data/processed/4B_fire_kg_graphrag",)
    review_queue_paths: tuple[str, ...] = ("data/processed/static_update/review_queue.jsonl",)
    experiment_roots: tuple[str, ...] = ("outputs/resource_experiments", "artifacts/fireagent_bench_v1/paper")
    dynamic_roots: tuple[str, ...] = ("schemas/dynamic_state_v1", "data/examples", "configs/runtime")
    freeze_roots: tuple[str, ...] = ("artifacts", "outputs")


@dataclass(frozen=True)
class VisualizationConfig:
    output_directory: str = "outputs/resource_admin/site"
    graph_depth_default: int = 2
    graph_max_nodes_default: int = 500
    self_contained_html: bool = True
    open_browser_after_export: bool = False


@dataclass(frozen=True)
class SafetyConfig:
    read_only_default: bool = True
    allow_review_queue_write: bool = False
    allow_processed_asset_write: bool = False
    allow_formal_bundle_overwrite: bool = False
    allow_automatic_approval: bool = False
    allow_automatic_rebuild: bool = False
    real_world_execution_allowed: bool = False
    allow_runtime_asset_mutation: bool = False


@dataclass(frozen=True)
class ResourceAdminConfig:
    schema_version: str
    config_id: str
    index: IndexConfig = field(default_factory=IndexConfig)
    sources: SourceConfig = field(default_factory=SourceConfig)
    visualization: VisualizationConfig = field(default_factory=VisualizationConfig)
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    source_path: Path | None = None
    repo_root: Path = PROJECT_ROOT

    @property
    def database_path(self) -> Path:
        path = Path(self.index.database_path)
        return path if path.is_absolute() else self.repo_root / path

    @property
    def output_directory(self) -> Path:
        path = Path(self.visualization.output_directory)
        return path if path.is_absolute() else self.repo_root / path


def validate_config_contract(config: ResourceAdminConfig) -> None:
    """Fail closed when v1 is asked to enable an unsupported unsafe mode."""

    if not config.index.deterministic_ordering:
        raise ValueError("resource-admin requires index.deterministic_ordering=true")
    if not config.visualization.self_contained_html:
        raise ValueError("resource-admin v1 requires visualization.self_contained_html=true")
    unsafe = {
        "allow_processed_asset_write": config.safety.allow_processed_asset_write,
        "allow_formal_bundle_overwrite": config.safety.allow_formal_bundle_overwrite,
        "allow_automatic_approval": config.safety.allow_automatic_approval,
        "allow_automatic_rebuild": config.safety.allow_automatic_rebuild,
        "real_world_execution_allowed": config.safety.real_world_execution_allowed,
        "allow_runtime_asset_mutation": config.safety.allow_runtime_asset_mutation,
    }
    enabled = sorted(key for key, value in unsafe.items() if value)
    if enabled:
        raise ValueError(
            "unsupported unsafe resource-admin configuration: " + ", ".join(enabled)
        )


def _mapping(value: Any) -> dict[str, Any]:
    return dict(value) if isinstance(value, dict) else {}


def _strings(value: Any, default: tuple[str, ...]) -> tuple[str, ...]:
    if not isinstance(value, list):
        return default
    return tuple(str(item) for item in value)


def load_config(path: Path | str = DEFAULT_CONFIG_PATH, *, repo_root: Path | None = None) -> ResourceAdminConfig:
    root = Path(repo_root or PROJECT_ROOT).resolve()
    config_path = Path(path)
    if not config_path.is_absolute():
        config_path = root / config_path
    if not config_path.is_file():
        raise FileNotFoundError(f"resource-admin config not found: {config_path}")
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"resource-admin config must be a mapping: {config_path}")
    if raw.get("schema_version") != "fireagent-resource-admin-config-v1":
        raise ValueError("unsupported resource-admin config schema_version")
    index = _mapping(raw.get("index"))
    sources = _mapping(raw.get("sources"))
    visualization = _mapping(raw.get("visualization"))
    safety = _mapping(raw.get("safety"))
    config = ResourceAdminConfig(
        schema_version=str(raw["schema_version"]),
        config_id=str(raw.get("config_id") or "resource_admin_default_v1"),
        index=IndexConfig(**{key: index[key] for key in IndexConfig.__dataclass_fields__ if key in index}),
        sources=SourceConfig(
            resource_bundle_configs=_strings(sources.get("resource_bundle_configs"), SourceConfig.resource_bundle_configs),
            rule_roots=_strings(sources.get("rule_roots"), SourceConfig.rule_roots),
            knowledge_roots=_strings(sources.get("knowledge_roots"), SourceConfig.knowledge_roots),
            review_queue_paths=_strings(sources.get("review_queue_paths"), SourceConfig.review_queue_paths),
            experiment_roots=_strings(sources.get("experiment_roots"), SourceConfig.experiment_roots),
            dynamic_roots=_strings(sources.get("dynamic_roots"), SourceConfig.dynamic_roots),
            freeze_roots=_strings(sources.get("freeze_roots"), SourceConfig.freeze_roots),
        ),
        visualization=VisualizationConfig(**{key: visualization[key] for key in VisualizationConfig.__dataclass_fields__ if key in visualization}),
        safety=SafetyConfig(**{key: safety[key] for key in SafetyConfig.__dataclass_fields__ if key in safety}),
        source_path=config_path.resolve(),
        repo_root=root,
    )
    validate_config_contract(config)
    return config


__all__ = ["DEFAULT_CONFIG_PATH", "ResourceAdminConfig", "load_config", "validate_config_contract"]
