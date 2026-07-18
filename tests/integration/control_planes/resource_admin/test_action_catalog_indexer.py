from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.control_planes.resource_admin.indexing.action_catalog_indexer import ActionCatalogIndexer
from fire_agent_demo.control_planes.resource_admin.models import Asset


def test_action_relations_require_explicit_ids_and_never_infer_from_text():
    explicit = Asset("RULE_EXPLICIT", "rule", metadata={"action_ids": ["ACT_ELECTRICAL_POWER_CHECK"]})
    free_text = Asset("RULE_TEXT", "rule", title="electrical power check", metadata={})
    assets, hints, issues = ActionCatalogIndexer(PROJECT_ROOT).index([explicit, free_text])
    assert any(asset.asset_id == "ACT_ELECTRICAL_POWER_CHECK" for asset in assets)
    assert any(item["source"] == "RULE_EXPLICIT" and item["type"] == "REQUIRES" for item in hints)
    assert not any(item["source"] == "RULE_TEXT" for item in hints)
    assert any(item.issue_type == "rule_without_action_binding" and item.asset_id == "RULE_TEXT" for item in issues)
