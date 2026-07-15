from fire_agent_demo.resource_admin.cli.commands import main


def test_cli_help_and_dashboard(mini_control_plane, capsys):
    config_path = mini_control_plane["root"] / "admin.yaml"
    database = mini_control_plane["database"].as_posix()
    config_path.write_text(f"schema_version: fireagent-resource-admin-config-v1\nconfig_id: test\nindex:\n  database_path: '{database}'\nsources:\n  resource_bundle_configs: [configs/resources/*.yaml]\n", encoding="utf-8")
    assert main(["--config", str(config_path), "dashboard", "--format", "json"]) == 0
    assert "asset_count" in capsys.readouterr().out
