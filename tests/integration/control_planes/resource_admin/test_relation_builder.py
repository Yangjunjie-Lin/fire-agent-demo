from fire_agent_demo.control_planes.resource_admin.storage.database import connect_database
from fire_agent_demo.control_planes.resource_admin.storage.repository import ResourceAdminRepository


def test_explicit_relations_are_projected(mini_control_plane):
    relations = ResourceAdminRepository(connect_database(mini_control_plane["database"])).list_relations()
    assert any(item["source_asset_id"] == "CHK_1" and item["target_asset_id"] == "RULE_1" for item in relations)
    assert any(item["source_asset_id"] == "TRIPLE_1" and item["target_asset_id"] == "CHK_1" for item in relations)
