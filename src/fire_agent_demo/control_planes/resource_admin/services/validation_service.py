from __future__ import annotations

from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.resource_admin.contracts import ContractValidator
from fire_agent_demo.control_planes.resource_admin.services.bundle_service import BundleService
from fire_agent_demo.control_planes.resource_admin.services.common import open_repository
from fire_agent_demo.control_planes.resource_admin.services.dashboard_service import DashboardService
from fire_agent_demo.control_planes.resource_admin.services.experiment_service import ExperimentService
from fire_agent_demo.control_planes.resource_admin.services.graph_service import GraphService
from fire_agent_demo.control_planes.resource_admin.services.quality_service import QualityService
from fire_agent_demo.control_planes.resource_admin.storage.database import connect_database


class ValidationService:
    """Validate the persisted projection and every public generated contract."""

    def __init__(self, database_path: Path | str, *, repo_root: Path):
        self.database_path = Path(database_path)
        self.repo_root = Path(repo_root).resolve()
        self.repository = open_repository(database_path)
        self.contracts = ContractValidator(self.repo_root)

    def run(self) -> dict[str, Any]:
        assets = [self._asset_payload(item) for item in self.repository.list_assets()]
        relations = [self._relation_payload(item) for item in self.repository.list_relations()]
        self.contracts.validate_many("asset.schema.json", assets)
        self.contracts.validate_many("relation.schema.json", relations)
        dashboard = DashboardService(self.database_path).overview()
        quality = QualityService(self.database_path).report()
        experiments = ExperimentService(self.database_path).lineage()
        self.contracts.validate("dashboard.schema.json", dashboard)
        self.contracts.validate("quality_report.schema.json", quality)
        self.contracts.validate("experiment_lineage.schema.json", experiments)
        latest = self.repository.latest_build()
        if latest is None:
            raise ValueError("resource-admin index has no build manifest")
        index_manifest = {
            "build_id": latest["build_id"],
            "source_tree_sha": latest["source_tree_sha"],
            "resource_admin_index_sha256": latest.get("resource_admin_index_sha256") or self.repository.canonical_fingerprint(),
            "asset_count": latest["asset_count"],
            "relation_count": latest["relation_count"],
            "quality_issue_count": latest["quality_issue_count"],
            "source_fingerprints": latest.get("source_fingerprints_json") or {},
            "warnings": latest.get("warnings_json") or [],
            "database_path": str(self.database_path),
            "build_mode": latest.get("build_mode") or "full_deterministic_rebuild",
            "existing_index_reused": False,
            "ephemeral_index": bool(latest.get("ephemeral_index")),
            "reusable_by_later_processes": bool(latest.get("reusable_by_later_processes", 1)),
        }
        self.contracts.validate("index_manifest.schema.json", index_manifest)
        graphs = {}
        service = GraphService(self.database_path)
        for view in ("all", "lineage", "rule-evidence", "review", "experiment", "quality"):
            graph = service.query(view=view, max_nodes=500)
            self.contracts.validate("graph.schema.json", graph)
            graphs[view] = graph["resource_admin_graph_sha256"]
        for bundle in self.repository.list_bundles():
            graph = service.query(view="bundle", bundle_id=bundle["bundle_id"], max_nodes=500)
            self.contracts.validate("graph.schema.json", graph)
            graphs[f"bundle:{bundle['bundle_id']}"] = graph["resource_admin_graph_sha256"]
        bundles = self.repository.list_bundles()
        if len(bundles) >= 2:
            diff = BundleService(self.repo_root).compare(bundles[0]["config_path"], bundles[1]["config_path"])
            self.contracts.validate("bundle_diff.schema.json", diff)
        connection = connect_database(self.database_path)
        foreign_keys = connection.execute("PRAGMA foreign_keys").fetchone()[0]
        journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
        connection.close()
        return {
            "schema_version": "fireagent-resource-admin-validation-v1",
            "database_foreign_keys": foreign_keys == 1,
            "database_journal_mode": str(journal_mode).lower(),
            "asset_schema_valid": True, "relation_schema_valid": True,
            "dashboard_schema_valid": True, "graph_schema_valid": True,
            "quality_report_schema_valid": True, "bundle_diff_schema_valid": True,
            "index_manifest_schema_valid": True, "experiment_lineage_schema_valid": True,
            "graph_shas": graphs, "read_only_default": True,
            "allow_automatic_approval": False, "allow_automatic_rebuild": False,
            "real_world_execution_allowed": False, "paid_api_used": False,
        }

    @staticmethod
    def _asset_payload(row: dict[str, Any]) -> dict[str, Any]:
        payload = dict(row)
        payload["metadata"] = payload.pop("metadata_json", {})
        payload["formal_eligible"] = bool(payload.get("formal_eligible"))
        return payload

    @staticmethod
    def _relation_payload(row: dict[str, Any]) -> dict[str, Any]:
        payload = dict(row)
        payload["provenance"] = payload.pop("provenance_json", {})
        return payload
