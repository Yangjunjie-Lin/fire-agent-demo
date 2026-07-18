from __future__ import annotations

import pytest

from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.control_planes.resource_admin.contracts import ContractValidationError, ContractValidator
from fire_agent_demo.control_planes.resource_admin.services.validation_service import ValidationService
from fire_agent_demo.control_planes.resource_admin.visualization.dashboard_exporter import SiteExporter


def _valid_asset():
    return {"asset_id": "A", "asset_type": "rule", "resource_layer": "Normative Rule Context", "title": None, "review_status": "approved", "source_path": None, "source_id": None, "parent_asset_id": None, "language": None, "jurisdiction": None, "version": None, "sha256": "a" * 64, "content_fingerprint": None, "formal_eligible": True, "metadata": {}, "created_at": None, "updated_at": None}


def test_all_actual_persisted_and_generated_payloads_validate(mini_control_plane):
    result = ValidationService(mini_control_plane["database"], repo_root=mini_control_plane["root"]).run()
    assert result["asset_schema_valid"] is True
    assert result["relation_schema_valid"] is True
    assert result["graph_schema_valid"] is True


def test_unknown_types_invalid_sha_and_extra_fields_are_rejected():
    validator = ContractValidator(PROJECT_ROOT)
    payload = _valid_asset()
    payload["asset_type"] = "invented"
    with pytest.raises(ContractValidationError):
        validator.validate("asset.schema.json", payload)
    payload = _valid_asset()
    payload["sha256"] = "bad"
    with pytest.raises(ContractValidationError):
        validator.validate("asset.schema.json", payload)
    payload = _valid_asset()
    payload["unexpected"] = True
    with pytest.raises(ContractValidationError):
        validator.validate("asset.schema.json", payload)
    relation = {"relation_id": "R", "source_asset_id": "A", "target_asset_id": "B", "relation_type": "INVENTED", "confidence": None, "review_status": None, "provenance": {}, "created_at": None}
    with pytest.raises(ContractValidationError):
        validator.validate("relation.schema.json", relation)


def test_site_export_schema_failure_keeps_old_site(mini_control_plane, tmp_path, monkeypatch):
    output = tmp_path / "site"
    output.mkdir()
    sentinel = output / "old-site.txt"
    sentinel.write_text("preserve me", encoding="utf-8")
    real_validate = ContractValidator.validate

    def fail_dashboard(self, schema_name, payload):
        if schema_name == "dashboard.schema.json":
            raise ContractValidationError("injected schema failure")
        return real_validate(self, schema_name, payload)

    monkeypatch.setattr(ContractValidator, "validate", fail_dashboard)
    with pytest.raises(ContractValidationError, match="injected"):
        SiteExporter(mini_control_plane["database"], repo_root=mini_control_plane["root"]).export(output)
    assert sentinel.read_text(encoding="utf-8") == "preserve me"
    assert not list(tmp_path.glob("site.tmp.*"))
