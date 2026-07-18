from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from fire_agent_demo.control_planes.resource_admin.config import (
    ResourceAdminConfig,
    validate_config_contract,
)
from fire_agent_demo.control_planes.resource_admin.contracts import ContractValidator
from fire_agent_demo.control_planes.resource_admin.constants import SCHEMA_VERSION
from fire_agent_demo.control_planes.resource_admin.indexing.asset_indexer import AssetIndexer, sha256_bytes, stable_issue_id
from fire_agent_demo.control_planes.resource_admin.indexing.action_catalog_indexer import ActionCatalogIndexer
from fire_agent_demo.control_planes.resource_admin.indexing.bundle_indexer import BundleIndexer
from fire_agent_demo.control_planes.resource_admin.indexing.dynamic_resource_indexer import DynamicResourceIndexer
from fire_agent_demo.control_planes.resource_admin.indexing.experiment_indexer import ExperimentIndexer
from fire_agent_demo.control_planes.resource_admin.indexing.freeze_indexer import FreezeIndexer
from fire_agent_demo.control_planes.resource_admin.indexing.path_policy import (
    is_resource_admin_generated_output,
)
from fire_agent_demo.control_planes.resource_admin.indexing.quality_scanner import QualityScanner
from fire_agent_demo.control_planes.resource_admin.indexing.relation_builder import RelationBuilder
from fire_agent_demo.control_planes.resource_admin.indexing.review_indexer import ReviewIndexer
from fire_agent_demo.control_planes.resource_admin.models import Asset, IndexBuildResult, QualityIssue
from fire_agent_demo.control_planes.resource_admin.storage.database import connect_database, rebuild_schema
from fire_agent_demo.control_planes.resource_admin.storage.repository import ResourceAdminRepository, canonical_json


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class IndexBuilder:
    """Build a complete disposable metadata index from authoritative files."""

    def __init__(self, config: ResourceAdminConfig):
        validate_config_contract(config)
        self.config = config
        self.last_connection = None

    def build(self, *, rebuild: bool = False, refresh: bool = False, no_cache: bool = False) -> IndexBuildResult:
        if rebuild and refresh:
            raise ValueError("--rebuild and --refresh are mutually exclusive")
        started_at = utc_now()
        warnings: list[str] = []
        roots = self._existing_roots((*self.config.sources.rule_roots, *self.config.sources.knowledge_roots), warnings, "asset root")
        bundle_paths = self._expand_patterns(self.config.sources.resource_bundle_configs, warnings, "bundle config")
        review_paths = self._existing_files(self.config.sources.review_queue_paths, warnings, "review queue")
        experiment_roots = self._existing_roots(self.config.sources.experiment_roots, warnings, "experiment root")
        dynamic_roots = self._existing_roots(self.config.sources.dynamic_roots, warnings, "dynamic root")
        freeze_roots = self._existing_roots(self.config.sources.freeze_roots, warnings, "freeze root")
        if not bundle_paths:
            raise FileNotFoundError("no resource bundle config matched; at least one bundle is required")

        fingerprints = self._fingerprints(
            roots, bundle_paths, review_paths, experiment_roots,
            dynamic_roots, freeze_roots,
        )
        source_tree_sha = sha256_bytes(canonical_json(fingerprints).encode("utf-8"))
        build_id = "build:" + source_tree_sha[:24]
        database_exists = self.config.database_path.is_file()
        if no_cache:
            build_mode = "full_deterministic_refresh" if refresh else "full_deterministic_rebuild"
        elif rebuild:
            build_mode = "full_deterministic_rebuild"
        elif not database_exists:
            if refresh:
                raise FileNotFoundError(
                    "resource-admin index does not exist; use --rebuild before --refresh"
                )
            if not self.config.index.rebuild_by_default:
                raise FileNotFoundError(
                    "resource-admin index does not exist; use --rebuild explicitly"
                )
            build_mode = "full_deterministic_rebuild"
        else:
            existing_connection = connect_database(self.config.database_path)
            existing_repository = ResourceAdminRepository(existing_connection)
            latest = existing_repository.latest_build()
            if latest is None:
                existing_connection.close()
                if refresh:
                    raise RuntimeError(
                        "resource-admin index has no build metadata; use --rebuild"
                    )
                if not self.config.index.rebuild_by_default:
                    raise RuntimeError(
                        "resource-admin index has no build metadata; use --rebuild"
                    )
                build_mode = "full_deterministic_rebuild"
            else:
                previous = dict(latest.get("source_fingerprints_json") or {})
                changed = previous != fingerprints
                if refresh and not changed:
                    return self._reuse_result(
                        existing_repository,
                        latest,
                        fingerprints=fingerprints,
                        warnings=warnings,
                        build_mode="refresh_no_changes",
                    )
                if refresh and changed:
                    existing_connection.close()
                    build_mode = "full_deterministic_refresh"
                elif not refresh and not self.config.index.verify_source_fingerprints:
                    return self._reuse_result(
                        existing_repository,
                        latest,
                        fingerprints=previous,
                        warnings=warnings,
                        build_mode="existing_index_reused_unverified",
                    )
                elif not refresh and not changed:
                    return self._reuse_result(
                        existing_repository,
                        latest,
                        fingerprints=fingerprints,
                        warnings=warnings,
                        build_mode="existing_index_reused",
                    )
                elif not refresh:
                    existing_connection.close()
                    raise RuntimeError(
                        "resource-admin authoritative sources changed; use --refresh or --rebuild"
                    )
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
        known_bundles = {
            item.bundle_id: item.resource_bundle_sha256 for item in bundles
        }
        experiment_assets, experiments, experiment_hints, experiment_issues = ExperimentIndexer(self.config.repo_root).index(experiment_roots, known_bundles)
        self._merge_assets(asset_map, experiment_assets, issues)
        dynamic_assets, dynamic_hints, dynamic_issues = DynamicResourceIndexer(
            self.config.repo_root
        ).index(dynamic_roots)
        self._merge_assets(asset_map, dynamic_assets, issues)
        action_assets, action_hints, action_issues = ActionCatalogIndexer(
            self.config.repo_root
        ).index(list(asset_map.values()))
        self._merge_assets(asset_map, action_assets, issues)
        freeze_assets, freeze_hints, freeze_issues = FreezeIndexer(
            self.config.repo_root
        ).index(
            freeze_roots,
            known_bundles=known_bundles,
            known_run_ids={str(item["run_id"]) for item in experiments},
        )
        self._merge_assets(asset_map, freeze_assets, issues)
        all_hints = [
            *hints, *bundle_hints, *review_hints, *experiment_hints,
            *dynamic_hints, *action_hints, *freeze_hints,
        ]
        relations, relation_issues = RelationBuilder().build(all_hints, set(asset_map))
        quality_issues = QualityScanner().scan(
            sorted(asset_map.values(), key=lambda item: item.asset_id),
            relations,
            reviews,
            [
                *issues, *bundle_issues, *experiment_issues, *dynamic_issues,
                *action_issues, *freeze_issues, *relation_issues,
            ],
        )
        contracts = ContractValidator(self.config.repo_root)
        contracts.validate_many(
            "asset.schema.json",
            [item.to_dict() for item in sorted(asset_map.values(), key=lambda item: item.asset_id)],
        )
        contracts.validate_many(
            "relation.schema.json", [item.to_dict() for item in relations]
        )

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
                "resource_admin_index_sha256": index_sha,
                "build_mode": build_mode,
                "ephemeral_index": no_cache,
                "reusable_by_later_processes": not no_cache,
            })
        result = IndexBuildResult(
            build_id,
            source_tree_sha,
            index_sha,
            counts["assets"],
            counts["relations"],
            counts["quality_issues"],
            fingerprints,
            tuple(sorted(set(warnings))),
            None if no_cache else database_path,
            build_mode,
            False,
            no_cache,
            not no_cache,
        )
        contracts.validate("index_manifest.schema.json", result.to_dict())
        return result

    def _reuse_result(
        self,
        repository: ResourceAdminRepository,
        latest: dict[str, object],
        *,
        fingerprints: dict[str, str],
        warnings: list[str],
        build_mode: str,
    ) -> IndexBuildResult:
        counts = repository.counts()
        index_sha = str(
            latest.get("resource_admin_index_sha256")
            or repository.canonical_fingerprint()
        )
        result = IndexBuildResult(
            str(latest["build_id"]),
            str(latest["source_tree_sha"]),
            index_sha,
            counts["assets"],
            counts["relations"],
            counts["quality_issues"],
            fingerprints,
            tuple(sorted(set(warnings))),
            str(self.config.database_path),
            build_mode,
            True,
            False,
            True,
        )
        ContractValidator(self.config.repo_root).validate(
            "index_manifest.schema.json", result.to_dict()
        )
        repository.connection.close()
        return result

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

    def _fingerprints(self, roots: list[Path], bundles: list[Path], reviews: list[Path], experiments: list[Path], dynamic_roots: list[Path], freeze_roots: list[Path]) -> dict[str, str]:
        files: set[Path] = set(bundles) | set(reviews)
        for root in roots:
            if root.is_file(): files.add(root)
            elif root.is_dir(): files.update(path for path in root.rglob("*.jsonl") if path.is_file())
        for root in experiments:
            if root.is_file(): files.add(root)
            elif root.is_dir(): files.update(path for path in root.rglob("*.json") if "manifest" in path.name.lower() or "experiment" in path.name.lower())
        for root in dynamic_roots:
            if root.is_file():
                files.add(root)
            elif root.is_dir():
                files.update(path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in {".json", ".yaml", ".yml"})
        for root in freeze_roots:
            if not root.is_dir():
                continue
            files.update(root.glob("*/reports/*freeze*.md"))
            files.update(root.glob("*/**/reports/*freeze*.md"))
            files.update(root.glob("*/manifests/*.json"))
            files.update(root.glob("*/**/manifests/*.json"))
            if root.name.startswith("freeze_"):
                files.update(path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in {".json", ".md"})
            else:
                for directory in root.glob("freeze_*"):
                    files.update(path for path in directory.rglob("*") if path.is_file() and path.suffix.lower() in {".json", ".md"})
        action_catalog = (
            self.config.repo_root
            / "src/fire_agent_demo/runtime/stages/decision/agent_brain/service.py"
        )
        if action_catalog.is_file():
            files.add(action_catalog)
        files = {
            path
            for path in files
            if not is_resource_admin_generated_output(
                path,
                repo_root=self.config.repo_root,
            )
        }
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
