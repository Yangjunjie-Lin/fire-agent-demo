from fire_agent_demo.control_planes.resource_admin.visualization.dashboard_exporter import SiteExporter


def test_offline_site_contains_no_external_runtime_dependency(mini_control_plane, tmp_path):
    manifest = SiteExporter(mini_control_plane["database"], repo_root=mini_control_plane["root"]).export(tmp_path / "site", max_nodes=20)
    html = "\n".join(path.read_text(encoding="utf-8") for path in (tmp_path / "site").glob("*.html"))
    assert manifest["external_network_requests"] == 0
    assert "cdn.jsdelivr" not in html and "unpkg.com" not in html and "fetch(" not in html
