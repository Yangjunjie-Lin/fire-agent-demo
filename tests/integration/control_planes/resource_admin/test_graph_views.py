from fire_agent_demo.control_planes.resource_admin.services.graph_service import GraphService
from fire_agent_demo.control_planes.resource_admin.visualization.dashboard_exporter import SiteExporter


def test_per_view_graphs_and_quality_nodes_are_exported(mini_control_plane, tmp_path):
    output = tmp_path / "site"
    manifest = SiteExporter(mini_control_plane["database"], repo_root=mini_control_plane["root"]).export(output, max_nodes=500)
    graph_dir = output / "data/graphs"
    for name in ("all.json", "lineage.json", "rule_evidence.json", "review.json", "experiment.json", "quality.json", "bundle_index.json", "bundle_mini_bundle_v1.json"):
        assert (graph_dir / name).is_file()
    quality = GraphService(mini_control_plane["database"]).query(view="quality", max_nodes=500)
    assert any(node["type"] == "quality_issue" for node in quality["nodes"])
    assert any(edge["type"] == "HAS_QUALITY_ISSUE" for edge in quality["edges"])
    assert "quality" in manifest["graph_shas"]
