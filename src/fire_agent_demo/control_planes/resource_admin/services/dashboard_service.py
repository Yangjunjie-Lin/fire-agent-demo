from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.resource_admin.constants import DASHBOARD_SCHEMA_VERSION, SEVERITIES
from fire_agent_demo.control_planes.resource_admin.contracts import ContractValidator
from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.control_planes.resource_admin.services.common import open_repository


class DashboardService:
    def __init__(self, database_path: Path | str): self.repository = open_repository(database_path)

    def overview(self) -> dict[str, Any]:
        assets = self.repository.list_assets()
        reviews = self.repository.list_reviews()
        quality = self.repository.list_quality_issues()
        bundles = self.repository.list_bundles()
        experiments = self.repository.list_experiments()
        latest = self.repository.latest_build() or {}
        type_counts = Counter(item["asset_type"] for item in assets)
        layer_counts = Counter(item.get("resource_layer") or "unassigned" for item in assets)
        review_counts = Counter(item.get("status") or "unknown" for item in reviews)
        severity_counts = Counter(item.get("severity") or "info" for item in quality)
        issue_counts = Counter(item.get("issue_type") or "unknown" for item in quality)
        experiment_bundles = Counter(item.get("bundle_id") for item in experiments if item.get("bundle_id"))
        eligible = sum(bool(item.get("formal_resource_eligible")) for item in bundles)
        blocked = len(bundles) - eligible
        development_bundle_ids = {
            item["bundle_id"] for item in bundles if item.get("allow_unreviewed_assets")
        }
        development_member_ids = {
            item["asset_id"] for item in self.repository.bundle_members()
            if item["bundle_id"] in development_bundle_ids
        }
        development_candidates = sum(
            item["asset_id"] in development_member_ids
            and str(item.get("review_status") or "").lower() not in {"approved", "reviewed"}
            for item in assets
        )
        formal_policy_blockers = sum(
            item.get("severity") == "critical"
            and item.get("issue_type") in {
                "formal_bundle_unreviewed_asset", "formal_approved_only_policy_violation",
                "formal_bundle_contains_unreviewed_asset", "missing_review_status",
            }
            for item in quality
        )
        current_bundle_sha = next((item.get("resource_bundle_sha256") for item in bundles if item.get("bundle_id") == "fireagent_resources_default_v1"), None)
        payload = {
            "schema_version": DASHBOARD_SCHEMA_VERSION,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "index_build_id": latest.get("build_id"),
            "source_tree_sha": latest.get("source_tree_sha"),
            "resource_admin_index_sha256": self.repository.canonical_fingerprint(),
            "asset_count": len(assets),
            "asset_type_counts": dict(sorted(type_counts.items())),
            "resource_layer_counts": dict(sorted(layer_counts.items())),
            "review_status_counts": dict(sorted(review_counts.items())),
            "quality_severity_counts": {name: severity_counts.get(name, 0) for name in SEVERITIES},
            "quality_issue_type_counts": dict(sorted(issue_counts.items())),
            "bundle_status": {"total": len(bundles), "eligible": eligible, "blocked": blocked},
            "formal_eligibility": {item["bundle_id"]: bool(item.get("formal_resource_eligible")) for item in bundles},
            "bundle_blocking_reasons": {item["bundle_id"]: (item.get("manifest_json") or {}).get("validation_error") for item in bundles if (item.get("manifest_json") or {}).get("validation_error")},
            "current_bundle_sha": current_bundle_sha,
            "dangling_triples": issue_counts.get("dangling_triple_source", 0),
            "rules_without_evidence": issue_counts.get("rule_without_evidence", 0),
            "evidence_without_source": issue_counts.get("evidence_without_source", 0),
            "pending_review": review_counts.get("pending", 0),
            "stale_review_items": issue_counts.get("stale_review_item", 0),
            "most_used_bundle": experiment_bundles.most_common(1)[0][0] if experiment_bundles else None,
            "experiment_count": len(experiments),
            "development_candidate_assets": development_candidates,
            "formal_policy_blockers": formal_policy_blockers,
            "warnings": latest.get("warnings_json") or [],
            "real_world_execution_allowed": False,
        }
        ContractValidator(PROJECT_ROOT).validate("dashboard.schema.json", payload)
        return payload
