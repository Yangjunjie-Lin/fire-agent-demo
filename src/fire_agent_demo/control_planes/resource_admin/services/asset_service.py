from __future__ import annotations

from pathlib import Path
from typing import Any

from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.control_planes.resource_admin.contracts import ContractValidator
from fire_agent_demo.control_planes.resource_admin.services.common import open_repository


class AssetService:
    def __init__(self, database_path: Path | str): self.repository = open_repository(database_path)

    def get(self, asset_id: str) -> dict[str, Any]:
        asset = self.repository.get_asset(asset_id)
        if asset is None:
            raise KeyError(f"unknown asset_id: {asset_id}")
        relations = self.repository.list_relations(asset_id=asset_id)
        memberships = [item for item in self.repository.bundle_members() if item["asset_id"] == asset_id]
        experiments = [item for item in self.repository.list_experiments() if item.get("bundle_id") in {member["bundle_id"] for member in memberships}]
        contract_asset = self._contract_asset(asset)
        return {
            **contract_asset,
            "bundle_membership": memberships,
            "upstream_relations": [item for item in relations if item["target_asset_id"] == asset_id],
            "downstream_relations": [item for item in relations if item["source_asset_id"] == asset_id],
            "quality_issues": self.repository.list_quality_issues(asset_id=asset_id),
            "used_by_experiments": experiments,
        }

    def list(self, **filters: str | None) -> list[dict[str, Any]]:
        assets = self.repository.list_assets(asset_type=filters.get("asset_type"), resource_layer=filters.get("resource_layer"), review_status=filters.get("review_status"))
        return [self._contract_asset(item) for item in assets]

    @staticmethod
    def _contract_asset(asset: dict[str, Any]) -> dict[str, Any]:
        payload = dict(asset)
        payload["metadata"] = payload.pop("metadata_json", {})
        payload["formal_eligible"] = bool(payload.get("formal_eligible"))
        ContractValidator(PROJECT_ROOT).validate("asset.schema.json", payload)
        return payload
