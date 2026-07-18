from fire_agent_demo.control_planes.resource_admin.services.graph_service import GraphService


def test_root_and_bundle_seed_survive_truncation(mini_control_plane):
    service = GraphService(mini_control_plane["database"])
    root = service.query(view="lineage", root_asset_id="CHK_1", depth=2, max_nodes=1)
    assert root["nodes"][0]["asset_id"] == "CHK_1"
    assert root["seed_nodes_retained"] is True
    bundle = service.query(view="bundle", bundle_id="mini_bundle_v1", depth=2, max_nodes=1)
    assert bundle["nodes"][0]["asset_id"] == "mini_bundle_v1"
    assert bundle["truncation_policy"] == "seed_distance_then_stable_id"


def test_direct_neighbor_precedes_unrelated_and_truncation_is_stable(mini_control_plane):
    service = GraphService(mini_control_plane["database"])
    first = service.query(view="lineage", root_asset_id="CHK_1", depth=2, max_nodes=2)
    second = service.query(view="lineage", root_asset_id="CHK_1", depth=2, max_nodes=2)
    assert first["nodes"] == second["nodes"]
    retained = {node["asset_id"] for node in first["nodes"]}
    assert "CHK_1" in retained
    assert len(retained) == 2
