from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from fire_agent_demo.resource_admin.config import ResourceAdminConfig
from fire_agent_demo.resource_admin.constants import SCHEMA_VERSION
from fire_agent_demo.resource_admin.indexing.asset_indexer import AssetIndexer, sha256_bytes, stable_issue_id
from fire_agent_demo.resource_admin.indexing.bundle_indexer import BundleIndexer
from fire_agent_demo.resource_admin.indexing.experiment_indexer import ExperimentIndexer
from fire_agent_demo.resource_admin.indexing.quality_scanner import QualityScanner
from fire_agent_demo.resource_admin.indexing.relation_builder import RelationBuilder
from fire_agent_demo.resource_admin.indexing.review_indexer import ReviewIndexer
from fire_agent_demo.resource_admin.models import Asset, IndexBuildResult, QualityIssue
from fire_agent_demo.resource_admin.storage.database import connect_database, rebuild_schema
from fire_agent_demo.resource_admin.storage.repository import ResourceAdminRepository, canonical_json


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class IndexBuilder:
    """Build a complete disposable metadata index from authoritative files."""

    def __init__(self, config: ResourceAdminConfig):
        self.config = config
        self.last_connection = None

    def build(self, *, rebuild: bool = False, refresh: bool = False, no_cache: bool = False) -> IndexBuildResult:
        started_at = utc_now()
        warnings: list[str] = []
        roots = self._existing_roots((*self.config.sources.rule_roots, *self.config.sources.knowledge_roots), warnings, "asset root")
        bundle_paths = self._expand_patterns(self.config.sources.resource_bundle_configs, warnings, "bundle config")
        review_paths = self._existing_files(self.config.sources.review_queue_paths, warnings, "review queue")
        experiment_roots = self._existing_roots(self.config.sources.experiment_roots, warnings, "experiment root")
        if not bundle_paths:
            raise FileNotFoundError("no resource bundle config matched; at least one bundle is required")

        fingerprints = self._fingerprints(roots, bundle_paths, review_paths, experiment_roots)
        source_tree_sha = sha256_bytes(canonical_json(fingerprints).encode("utf-8"))
        build_id = "build:" + source_tree_sha[:24]
        database_path = ":memory:" if no_cache else str(self.config.database_path)
        connection = connect_database(database_path)
        self.last_connection = connection
        # refresh is intentionally a full deterministic refresh in v1.
        rebuild_schema(connection)
        repository = ResourceAdminRepository(connection)

        base_assets, hints, issues = AssetIndexer(self.config.repo_root).index(roots)
        asset_map: dict[str, Asset] = {item.asset_id: item for item in base_assets}
        bundle_assets, bundles, members, bundle_hints, bundle_issues = BundleIndexer(self.config.repo_root).index(bundle_paths, set(asset_map))
        self._merge_assets(asset_map, bundle_assets, issues)
        review_assets, reviews, review_hints = ReviewIndexer(self.config.repo_root).index(review_paths)
        self._merge_assets(asset_map, review_assets, issues)
        experiment_assets, experiments, experiment_hints, experiment_issues = ExperimentIndexer(self.config.repo_root).index(experiment_roots, {item.bundle_id for item in bundles})
        self._merge_assets(asset_map, experiment_assets, issues)
        all_hints = [*hints, *bundle_hints, *review_hints, *experiment_hints]
        relations, relation_issues = RelationBuilder().build(all_hints, set(asset_map))
        quality_issues = QualityScanner().scan(sorted(asset_map.values(), key=lambda item: item.asset_id), relations, reviews, [*issues, *bundle_issues, *experiment_issues, *relation_issues])

        with connection:
            for asset in sorted(asset_map.values(), key=lambda item: item.asset_id): repository.add_asset(asset)
            for bundle in bundles: repository.add_bundle(bundle)
            for review in reviews: repository.add_review(review)
            for experiment in experiments: repository.add_experiment(experiment)
            for relation in relations: repository.add_relation(relation)
            for bundle_id, asset_id, member_type in members:
                if asset_id in asset_map: repository.add_bundle_member(bundle_id, asset_id, member_type)
            for issue in quality_issues: repository.add_quality_issue(issue)
        index_sha = repository.canonical_fingerprint()
        counts = repository.counts()
        finished_at = utc_now()
        with connection:
            repository.add_index_build({
                "build_id": build_id, "schema_version": SCHEMA_VERSION, "source_tree_sha": source_tree_sha,
                "started_at": started_at, "finished_at": finished_at, "status": "completed",
                "asset_count": counts["assets"], "relation_count": counts["relations"],
                "quality_issue_count": counts["quality_issues"], "source_fingerprints": fingerprints,
                "warnings": sorted(set(warnings)),
            })
        return IndexBuildResult(build_id, source_tree_sha, index_sha, counts["assets"], counts["relations"], counts["quality_issues"], fingerprints, tuple(sorted(set(warnings))), None if no_cache else database_path, "full_deterministic_refresh" if refresh else "full_deterministic_rebuild")

    def _resolve(self, value: str) -> Path:
        path = Path(value)
        return path.resolve() if path.is_absolute() else (self.config.repo_root / path).resolve()

    def _existing_roots(self, values: Iterable[str], warnings: list[str], label: str) -> list[Path]:
        result = []
        for value in values:
            path = self._resolve(value)
            if path.exists(): result.append(path)
            else: warnings.append(f"optional {label} missing: {value}")
        return result

    def _existing_files(self, values: Iterable[str], warnings: list[str], label: str) -> list[Path]:
        return [path for path in self._existing_roots(values, warnings, label) if path.is_file()]

    def _expand_patterns(self, patterns: Iterable[str], warnings: list[str], label: str) -> list[Path]:
        paths: set[Path] = set()
        for pattern in patterns:
            path = Path(pattern)
            if path.is_absolute():
                parent, name = path.parent, path.name
                matches = list(parent.glob(name))
            else:
                matches = list(self.config.repo_root.glob(pattern))
            if not matches: warnings.append(f"optional {label} pattern matched nothing: {pattern}")
            paths.update(item.resolve() for item in matches if item.is_file())
        return sorted(paths, key=lambda item: item.as_posix())

    def _fingerprints(self, roots: list[Path], bundles: list[Path], reviews: list[Path], experiments: list[Path]) -> dict[str, str]:
        files: set[Path] = set(bundles) | set(reviews)
        for root in roots:
            if root.is_file(): files.add(root)
            elif root.is_dir(): files.update(path for path in root.rglob("*.jsonl") if path.is_file())
        for root in experiments:
            if root.is_file(): files.add(root)
            elif root.is_dir(): files.update(path for path in root.rglob("*.json") if "manifest" in path.name.lower() or "experiment" in path.name.lower())
        result = {}
        for path in sorted(files, key=lambda item: item.as_posix()):
            try: key = path.relative_to(self.config.repo_root).as_posix()
            except ValueError: key = path.as_posix()
            result[key] = hashlib.sha256(path.read_bytes()).hexdigest()
        return result

    @staticmethod
    def _merge_assets(target: dict[str, Asset], incoming: list[Asset], issues: list[QualityIssue]) -> None:
        for asset in incoming:
            if asset.asset_id in target:
                issues.append(QualityIssue(stable_issue_id("duplicate_asset_id", asset.asset_id, asset.source_path), "duplicate_asset_id", "critical", asset.asset_id, f"duplicate asset ID {asset.asset_id}", details={"duplicate_source_path": asset.source_path}))
            else:
                target[asset.asset_id] = asset
