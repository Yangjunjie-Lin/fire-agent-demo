from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.control_planes.resource_admin.indexing.dynamic_resource_indexer import DynamicResourceIndexer


def test_committed_4c_schema_snapshot_and_policy_are_indexed():
    roots = [PROJECT_ROOT / item for item in ("schemas/dynamic_state_v1", "data/examples", "configs/runtime")]
    assets, hints, _ = DynamicResourceIndexer(PROJECT_ROOT).index(roots)
    types = {asset.asset_type for asset in assets}
    assert {"dynamic_state_schema", "dynamic_state_field", "dynamic_state_snapshot", "dynamic_policy"} <= types
    assert any(item["type"] == "DEFINES" for item in hints)
    assert any(item["type"] == "CONFORMS_TO" for item in hints)
    assert all(asset.resource_layer == "Operational State Context" for asset in assets)
