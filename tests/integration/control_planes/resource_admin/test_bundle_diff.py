from fire_agent_demo.control_planes.resource_admin.services.bundle_service import BundleService


def test_bundle_diff_contract(mini_control_plane):
    result = BundleService(mini_control_plane["root"]).compare(mini_control_plane["bundle"], mini_control_plane["bundle"])
    assert result["added_rules"] == []
    assert result["removed_triples"] == []
    assert len(result["bundle_diff_sha256"]) == 64
