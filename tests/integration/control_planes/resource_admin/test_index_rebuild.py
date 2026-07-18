from fire_agent_demo.control_planes.resource_admin.indexing.index_builder import IndexBuilder


def test_clean_rebuild_is_deterministic(mini_control_plane):
    first = mini_control_plane["result"]
    second = IndexBuilder(mini_control_plane["config"]).build(rebuild=True)
    assert first.source_tree_sha == second.source_tree_sha
    assert first.resource_admin_index_sha256 == second.resource_admin_index_sha256
    assert first.asset_count == second.asset_count
