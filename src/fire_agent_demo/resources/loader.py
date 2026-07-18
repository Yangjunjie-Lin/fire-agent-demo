"""Load FireAgent Resource Bundle YAML configs and static assets."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import yaml

from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_retriever import (
    load_evidence_chunks,
    load_kg_triples,
    select_usable_jsonl_candidate,
)
from fire_agent_demo.runtime.stages.context.evidence.knowledge.rule_matcher import load_rule_records
from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.resources.manifest import build_resource_manifest
from fire_agent_demo.resources.models import (
    CacheConfig,
    DynamicLayerConfig,
    KnowledgeLayerConfig,
    LoadedResourceBundle,
    ResourceBundleConfig,
    RuleLayerConfig,
    SafetyConfig,
)
from fire_agent_demo.resources.validation import (
    build_validation_report,
    validate_against_schema,
    validate_resource_bundle,
)

DEFAULT_RESOURCE_CONFIG_PATH = PROJECT_ROOT / "configs" / "resources" / "default_v1.yaml"


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _resolve_repo_root(repo_root: Path | None) -> Path:
    return Path(repo_root).resolve() if repo_root is not None else PROJECT_ROOT.resolve()


def _resolve_under_root(path: str | Path, *, repo_root: Path) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate.resolve()
    return (repo_root / candidate).resolve()


def parse_resource_bundle_config(
    raw: dict[str, Any],
    *,
    source_path: Path | None = None,
) -> ResourceBundleConfig:
    rule_raw = _as_dict(raw.get("rule_layer"))
    knowledge_raw = _as_dict(raw.get("knowledge_layer"))
    dynamic_raw = _as_dict(raw.get("dynamic_layer"))
    cache_raw = _as_dict(raw.get("cache"))
    safety_raw = _as_dict(raw.get("safety"))
    evidence_candidates = tuple(
        str(item)
        for item in (
            knowledge_raw.get("evidence_file_candidates")
            or (
                "evidence_chunks.jsonl",
                "chunks.jsonl",
                "kg_evidence_chunks.jsonl",
            )
        )
    )
    triple_candidates = tuple(
        str(item)
        for item in (
            knowledge_raw.get("triple_file_candidates")
            or ("triples.jsonl", "kg_triples.jsonl")
        )
    )
    return ResourceBundleConfig(
        schema_version=str(raw.get("schema_version") or "fireagent-resource-bundle-v1"),
        bundle_id=str(raw.get("bundle_id") or ""),
        description=str(raw.get("description") or ""),
        rule_layer=RuleLayerConfig(
            enabled=bool(rule_raw.get("enabled", True)),
            directory=str(rule_raw.get("directory") or "data/processed/4A_cag_rules"),
            stable_rules_file=str(
                rule_raw.get("stable_rules_file") or "stable_rules.jsonl"
            ),
            safety_constraints_file=str(
                rule_raw.get("safety_constraints_file") or "safety_constraints.jsonl"
            ),
            sop_templates_file=str(
                rule_raw.get("sop_templates_file") or "sop_templates.jsonl"
            ),
            top_k=int(rule_raw.get("top_k", 5)),
        ),
        knowledge_layer=KnowledgeLayerConfig(
            enabled=bool(knowledge_raw.get("enabled", True)),
            directory=str(
                knowledge_raw.get("directory") or "data/processed/4B_fire_kg_graphrag"
            ),
            evidence_file_candidates=evidence_candidates,
            triple_file_candidates=triple_candidates,
            top_k=int(knowledge_raw.get("top_k", 5)),
            require_triples=bool(knowledge_raw.get("require_triples", False)),
        ),
        dynamic_layer=DynamicLayerConfig(
            enabled=bool(dynamic_raw.get("enabled", True)),
            default_backend=str(dynamic_raw.get("default_backend") or "none"),
            allow_case_snapshot=bool(dynamic_raw.get("allow_case_snapshot", True)),
            allow_cli_snapshot=bool(dynamic_raw.get("allow_cli_snapshot", True)),
            allow_default_mock=bool(dynamic_raw.get("allow_default_mock", False)),
        ),
        cache=CacheConfig(
            preload_at_experiment_start=bool(
                cache_raw.get("preload_at_experiment_start", True)
            ),
            immutable_during_run=bool(cache_raw.get("immutable_during_run", True)),
            verify_fingerprint_before_run=bool(
                cache_raw.get("verify_fingerprint_before_run", True)
            ),
        ),
        safety=SafetyConfig(
            real_world_execution_allowed=False,
            allow_runtime_asset_mutation=False,
            allow_unreviewed_assets=bool(
                safety_raw.get("allow_unreviewed_assets", False)
            ),
        ),
        source_path=source_path,
    )


def load_resource_bundle_config(
    path: Path | str,
    *,
    repo_root: Path | None = None,
) -> ResourceBundleConfig:
    root = _resolve_repo_root(repo_root)
    config_path = Path(path)
    if not config_path.is_absolute():
        under_root = root / config_path
        if under_root.is_file():
            config_path = under_root
    config_path = config_path.resolve()
    if not config_path.is_file():
        raise FileNotFoundError(f"resource bundle config not found: {config_path}")

    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"resource bundle config must be a mapping: {config_path}")
    validate_against_schema(raw)
    return parse_resource_bundle_config(raw, source_path=config_path)


def load_resource_bundle(
    path: Path | str | None = None,
    *,
    repo_root: Path | None = None,
    validate: bool = True,
) -> LoadedResourceBundle:
    """Load YAML config and preload rule/evidence corpora once."""

    started = time.perf_counter()
    root = _resolve_repo_root(repo_root)
    config_path = Path(path) if path is not None else DEFAULT_RESOURCE_CONFIG_PATH
    if not config_path.is_absolute():
        under_root = root / config_path
        if under_root.is_file():
            config_path = under_root
    config_path = config_path.resolve()
    if not config_path.is_file():
        raise FileNotFoundError(f"resource bundle config not found: {config_path}")

    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"resource bundle config must be a mapping: {config_path}")
    if validate:
        validate_against_schema(raw)

    config = parse_resource_bundle_config(raw, source_path=config_path)
    rule_directory = _resolve_under_root(config.rule_layer.directory, repo_root=root)
    knowledge_directory = _resolve_under_root(
        config.knowledge_layer.directory, repo_root=root
    )

    rule_files = (
        rule_directory / config.rule_layer.stable_rules_file,
        rule_directory / config.rule_layer.safety_constraints_file,
        rule_directory / config.rule_layer.sop_templates_file,
    )
    evidence_file, evidence_candidate_skips = select_usable_jsonl_candidate(
        knowledge_directory, tuple(config.knowledge_layer.evidence_file_candidates)
    )
    triple_file, triple_candidate_skips = select_usable_jsonl_candidate(
        knowledge_directory, tuple(config.knowledge_layer.triple_file_candidates)
    )

    rule_records: list[dict[str, Any]] = []
    evidence_chunks: list[dict[str, Any]] = []
    kg_triples: list[dict[str, Any]] = []

    if config.rule_layer.enabled:
        if rule_directory.is_dir():
            rule_records = load_rule_records(rule_directory)
    if config.knowledge_layer.enabled:
        if evidence_file is not None:
            evidence_chunks = load_evidence_chunks(
                knowledge_directory, source_file=evidence_file
            )
        if triple_file is not None:
            kg_triples = load_kg_triples(
                knowledge_directory, source_file=triple_file
            )

    load_latency_ms = round((time.perf_counter() - started) * 1000.0, 3)
    load_metrics = {
        "resource_load_latency_ms": load_latency_ms,
        "rule_record_count": len(rule_records),
        "evidence_chunk_count": len(evidence_chunks),
        "kg_triple_count": len(kg_triples),
        "cache_mode": "preloaded_immutable",
        "cache_hit_count": 0,
        "cache_miss_count": 0,
        "resource_reload_count": 0,
        "reload_count": 0,
    }

    validation_report = build_validation_report(
        config=config,
        rule_directory=rule_directory,
        knowledge_directory=knowledge_directory,
        rule_records=rule_records,
        evidence_chunks=evidence_chunks,
        kg_triples=kg_triples,
        rule_files=list(rule_files),
        evidence_file=evidence_file,
        triple_file=triple_file,
    )

    bundle = LoadedResourceBundle(
        config=config,
        rule_records=rule_records,
        evidence_chunks=evidence_chunks,
        kg_triples=kg_triples,
        manifest={},
        load_metrics=load_metrics,
        repo_root=root,
        rule_directory=rule_directory,
        knowledge_directory=knowledge_directory,
        evidence_file=evidence_file,
        triple_file=triple_file,
        rule_files=tuple(path for path in rule_files if path.is_file()),
        validation_report=validation_report,
        candidate_diagnostics={
            "evidence": evidence_candidate_skips,
            "triples": triple_candidate_skips,
        },
    )
    bundle.validation_report["candidate_diagnostics"] = bundle.candidate_diagnostics
    bundle.manifest = build_resource_manifest(bundle)
    bundle.load_metrics = {
        **load_metrics,
        "resource_load_latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
    }
    if validate:
        validate_resource_bundle(bundle)
    return bundle


__all__ = [
    "DEFAULT_RESOURCE_CONFIG_PATH",
    "build_resource_manifest",
    "load_resource_bundle",
    "load_resource_bundle_config",
    "parse_resource_bundle_config",
]
