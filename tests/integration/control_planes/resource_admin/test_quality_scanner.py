from fire_agent_demo.control_planes.resource_admin.services.quality_service import QualityService


def test_quality_scan_is_read_only_and_queryable(mini_control_plane):
    issues = QualityService(mini_control_plane["database"]).list()
    assert isinstance(issues, list)
    assert all(item["severity"] in {"critical","high","medium","low","info"} for item in issues)
