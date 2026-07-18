from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.shared.resources.loader import load_resource_bundle, load_resource_bundle_config
from fire_agent_demo.shared.resources.manifest import build_resource_manifest
from fire_agent_demo.shared.resources.validation import validate_resource_bundle
from fire_agent_demo.control_planes.resource_admin.indexing.asset_indexer import record_id, stable_issue_id
from fire_agent_demo.control_planes.resource_admin.models import Asset, BundleRecord, QualityIssue


class BundleIndexer:
    def __init__(self, repo_root: Path):
        self.repo_root = repo_root

    def index(self, paths: Iterable[Path], asset_ids: set[str]) -> tuple[list[Asset], list[BundleRecord], list[tuple[str, str, str]], list[dict[str, Any]], list[QualityIssue]]:
        assets: list[Asset] = []
        bundles: list[BundleRecord] = []
        members: list[tuple[str, str, str]] = []
        hints: list[dict[str, Any]] = []
        issues: list[QualityIssue] = []
        for path in sorted({Path(item).resolve() for item in paths}, key=lambda item: item.as_posix()):
            config = load_resource_bundle_config(path, repo_root=self.repo_root)
            bundle = load_resource_bundle(path, repo_root=self.repo_root, validate=False)
            manifest = build_resource_manifest(bundle)
            validation_error: str | None = None
            try:
                validate_resource_bundle(bundle)
            except (ValueError, FileNotFoundError) as exc:
                validation_error = str(exc)
                issues.append(QualityIssue(stable_issue_id("bundle_validation_failed", config.bundle_id), "bundle_validation_failed", "critical" if not config.safety.allow_unreviewed_assets else "high", config.bundle_id, f"bundle validation failed: {exc}", details={"config_path": self._relative(path)}))
            actual_status = str(manifest.get("actual_review_status") or "unknown")
            if not config.safety.allow_unreviewed_assets and actual_status != "approved_only":
                issues.append(QualityIssue(stable_issue_id("formal_bundle_contains_unreviewed_asset", config.bundle_id), "formal_bundle_contains_unreviewed_asset", "critical", config.bundle_id, f"formal bundle contains assets with review status {actual_status}"))
            if config.knowledge_layer.require_triples and not bundle.kg_triples:
                issues.append(QualityIssue(stable_issue_id("formal_bundle_missing_required_triples", config.bundle_id), "formal_bundle_missing_required_triples", "critical", config.bundle_id, "formal bundle requires triples but none were loaded"))
            layer_errors = [*(bundle.validation_report.get("rule_layer", {}).get("errors") or []), *(bundle.validation_report.get("knowledge_layer", {}).get("errors") or [])]
            if any("missing" in str(error).lower() or "no rule files" in str(error).lower() for error in layer_errors):
                issues.append(QualityIssue(stable_issue_id("bundle_missing_layer", config.bundle_id), "bundle_missing_layer", "critical", config.bundle_id, "bundle has a missing required resource layer", details={"errors": layer_errors}))
            manifest = {**manifest, "valid_for_development": validation_error is None or config.safety.allow_unreviewed_assets, "validation_error": validation_error, "validation_report": bundle.validation_report}
            config_sha = hashlib.sha256(path.read_bytes()).hexdigest()
            bundle_sha = manifest.get("resource_bundle_sha256")
            assets.append(Asset(config.bundle_id, "resource_bundle", title=config.description or config.bundle_id, review_status=str(manifest.get("actual_review_status") or "unknown"), source_path=self._relative(path), sha256=str(bundle_sha or config_sha), content_fingerprint=str(bundle_sha or config_sha), formal_eligible=bool(manifest.get("formal_resource_eligible")), metadata=manifest))
            bundles.append(BundleRecord(config.bundle_id, self._relative(path), config_sha, str(bundle_sha) if bundle_sha else None, actual_status, bool(manifest.get("formal_resource_eligible")), config.safety.allow_unreviewed_assets, config.knowledge_layer.require_triples, manifest))
            record_groups = ((bundle.rule_records, "rule"), (bundle.evidence_chunks, "evidence_chunk"), (bundle.kg_triples, "kg_triple"))
            for records, fallback_type in record_groups:
                for raw in records:
                    kind = str(raw.get("_record_kind") or fallback_type)
                    asset_type = "safety_constraint" if "constraint" in kind else "sop_template" if "sop" in kind else fallback_type
                    member_id = str(raw.get("_record_id") or raw.get("_chunk_id") or raw.get("_triple_id") or record_id(raw, asset_type) or "")
                    if member_id and member_id in asset_ids:
                        members.append((config.bundle_id, member_id, asset_type))
                        hints.append({"source": config.bundle_id, "type": "INCLUDES", "target": member_id, "provenance": {"config_path": self._relative(path), "loader": "load_resource_bundle"}})
        return assets, bundles, sorted(set(members)), hints, issues

    def _relative(self, path: Path) -> str:
        try:
            return path.relative_to(self.repo_root).as_posix()
        except ValueError:
            return path.as_posix()
