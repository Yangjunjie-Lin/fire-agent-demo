from fire_agent_demo.control_planes.resource_admin.storage.database import connect_database
from fire_agent_demo.control_planes.resource_admin.storage.repository import ResourceAdminRepository


def test_bundle_members_and_existing_validator_result(mini_control_plane):
    repository = ResourceAdminRepository(connect_database(mini_control_plane["database"]))
    bundle = repository.list_bundles()[0]
    assert bundle["bundle_id"] == "mini_bundle_v1"
    assert any(item["asset_id"] == "RULE_1" for item in repository.bundle_members("mini_bundle_v1"))
