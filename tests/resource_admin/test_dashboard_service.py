from fire_agent_demo.control_planes.resource_admin.services.dashboard_service import DashboardService


def test_dashboard_uses_index_data(mini_control_plane):
    dashboard = DashboardService(mini_control_plane["database"]).overview()
    assert dashboard["asset_count"] > 0
    assert dashboard["real_world_execution_allowed"] is False
    assert dashboard["source_tree_sha"] == mini_control_plane["result"].source_tree_sha
