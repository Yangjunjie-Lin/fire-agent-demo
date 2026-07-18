from fire_agent_demo.control_planes.resource_admin.services.asset_service import AssetService
from fire_agent_demo.control_planes.resource_admin.indexing.asset_indexer import AssetIndexer
import pytest


def test_assets_have_stable_business_ids(mini_control_plane):
    service = AssetService(mini_control_plane["database"])
    assert service.get("RULE_1")["asset_type"] == "rule"
    assert service.get("CHK_1")["asset_type"] == "evidence_chunk"


def test_duplicate_ids_become_critical_issue(tmp_path):
    path = tmp_path / "data/processed/4A_cag_rules/stable_rules.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text('{"rule_id":"R1","rule_statement":"a"}\n{"rule_id":"R1","rule_statement":"b"}\n', encoding="utf-8")
    _, _, issues = AssetIndexer(tmp_path).index([path.parent])
    assert any(item.issue_type == "duplicate_rule_id" and item.severity == "critical" for item in issues)


def test_malformed_jsonl_fails_clearly(tmp_path):
    path = tmp_path / "data/processed/4A_cag_rules/stable_rules.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text('{bad json}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="malformed JSONL"):
        AssetIndexer(tmp_path).index([path.parent])
