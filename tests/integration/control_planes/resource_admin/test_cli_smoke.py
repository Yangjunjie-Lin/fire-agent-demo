from fire_agent_demo.control_planes.resource_admin.cli.commands import main


def test_cli_help_and_dashboard(mini_control_plane, capsys):
    config_path = mini_control_plane["root"] / "admin.yaml"
    database = mini_control_plane["database"].as_posix()
    config_path.write_text(f"schema_version: fireagent-resource-admin-config-v1\nconfig_id: test\nindex:\n  database_path: '{database}'\nsources:\n  resource_bundle_configs: [configs/resources/*.yaml]\n", encoding="utf-8")
    assert main(["--config", str(config_path), "dashboard", "--format", "json"]) == 0
    assert "asset_count" in capsys.readouterr().out


def test_all_control_plane_subcommands_smoke(mini_control_plane, tmp_path, capsys, monkeypatch):
    config_path = mini_control_plane["root"] / "admin-smoke.yaml"
    database = mini_control_plane["database"].as_posix()
    config_path.write_text(f"""schema_version: fireagent-resource-admin-config-v1
config_id: smoke
index:
  database_path: '{database}'
sources:
  resource_bundle_configs: [configs/resources/*.yaml]
  rule_roots: [data/processed/4A_cag_rules]
  knowledge_roots: [data/processed/4B_fire_kg_graphrag]
  review_queue_paths: [data/processed/static_update/review_queue.jsonl]
  experiment_roots: [outputs/resource_experiments]
  dynamic_roots: []
  freeze_roots: []
visualization:
  output_directory: '{(tmp_path / "site").as_posix()}'
safety:
  allow_review_queue_write: false
""", encoding="utf-8")
    prefix = ["--config", str(config_path)]
    monkeypatch.setattr("fire_agent_demo.control_planes.resource_admin.cli.commands.load_config", lambda _path: mini_control_plane["config"])
    commands = [
        ["build-index", "--rebuild", "--format", "json"],
        ["dashboard", "--format", "json"],
        ["assets", "--asset-type", "rule", "--format", "json"],
        ["asset", "--asset-id", "RULE_1", "--format", "json"],
        ["graph", "--view", "quality", "--max-nodes", "20", "--format", "json"],
        ["impact", "--asset-id", "CHK_1", "--format", "json"],
        ["reviews", "--format", "json"],
        ["review-decide", "--candidate-id", "CAND_1", "--decision", "approved", "--reviewer", "Tester", "--format", "json"],
        ["bundle-validate", "--resource-config", "configs/resources/mini.yaml", "--format", "json"],
        ["bundle-diff", "--left", "configs/resources/mini.yaml", "--right", "configs/resources/mini.yaml", "--output-directory", str(tmp_path / "diff"), "--format", "json"],
        ["candidate-bundle", "--bundle-id", "candidate_v1", "--output", "outputs/resource_admin/candidate_bundles/candidate_v1.yaml", "--format", "json"],
        ["quality", "--format", "json"],
        ["experiments", "--execution-class", "unknown", "--format", "json"],
        ["export-site", "--output", str(tmp_path / "site"), "--no-open", "--format", "json"],
        ["fingerprints", "--format", "json"],
        ["validate-control-plane", "--format", "json"],
    ]
    for command in commands:
        assert main([*prefix, *command]) == 0, command
        capsys.readouterr()
    answers = iter(["0", "17"])
    monkeypatch.setattr("builtins.input", lambda _prompt="": next(answers))
    assert main([*prefix, "interactive"]) == 0
    assert "read_only_walkthrough" in capsys.readouterr().out
