from fire_agent_demo.control_planes.resource_admin.services.graph_service import GraphService


def test_graph_fingerprint_excludes_generation_time(mini_control_plane):
    service = GraphService(mini_control_plane["database"])
    assert service.query(max_nodes=10)["resource_admin_graph_sha256"] == service.query(max_nodes=10)["resource_admin_graph_sha256"]
