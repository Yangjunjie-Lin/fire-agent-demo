from fire_agent_demo.resource_admin.services.experiment_service import ExperimentService


def test_manifest_backed_experiment_lineage(mini_control_plane):
    result = ExperimentService(mini_control_plane["database"]).lineage("run_1")
    assert result["experiments"][0]["bundle_id"] == "mini_bundle_v1"
    assert any(item["relation_type"] == "USES_BUNDLE" for item in result["relations"])
