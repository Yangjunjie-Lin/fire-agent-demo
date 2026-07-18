from fire_agent_demo.control_planes.resource_admin.services.graph_service import GraphService


def test_graph_filters_depth_and_deterministic_truncation(mini_control_plane):
    service = GraphService(mini_control_plane["database"])
    graph = service.query(view="bundle", bundle_id="mini_bundle_v1", depth=1, max_nodes=3)
    assert graph["truncated"] is True
    assert graph["omitted_node_count"] > 0
    assert graph["resource_admin_graph_sha256"] == service.query(view="bundle", bundle_id="mini_bundle_v1", depth=1, max_nodes=3)["resource_admin_graph_sha256"]
