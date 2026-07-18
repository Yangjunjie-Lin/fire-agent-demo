import json

from dataclasses import replace

from fire_agent_demo.control_planes.resource_admin.indexing.index_builder import IndexBuilder
from fire_agent_demo.control_planes.resource_admin.indexing.freeze_indexer import FreezeIndexer


def test_freeze_links_only_explicit_bundle_and_run(tmp_path):
    report = tmp_path / "artifacts/demo/reports/stage_freeze.md"
    report.parent.mkdir(parents=True)
    report.write_text("""# Freeze\n\nValidated source HEAD: `aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`\nResource Bundle ID: `bundle_v1`\nResource Bundle SHA: `bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb`\nRun ID: `run_1`\nFormal Freeze Status: passed\n""", encoding="utf-8")
    assets, hints, _ = FreezeIndexer(tmp_path).index([tmp_path / "artifacts"], known_bundles={"bundle_v1": "b" * 64}, known_run_ids={"run_1"})
    assert any(asset.asset_type == "freeze_snapshot" for asset in assets)
    targets = {item["target"] for item in hints if item["type"] == "FREEZES"}
    assert targets == {"bundle_v1", "run_1"}
    assert any(item["type"] == "PRODUCES_REPORT" for item in hints)


def test_unstructured_markdown_does_not_infer_freeze(tmp_path):
    report = tmp_path / "artifacts/demo/reports/named_freeze.md"
    report.parent.mkdir(parents=True)
    report.write_text("# Freeze-like title only\n", encoding="utf-8")
    assets, hints, _ = FreezeIndexer(tmp_path).index([tmp_path / "artifacts"], known_bundles={}, known_run_ids=set())
    assert not any(asset.asset_type == "freeze_snapshot" for asset in assets)
    assert not any(item["type"] == "FREEZES" for item in hints)


def test_freeze_output_files_participate_in_source_fingerprints(mini_control_plane, tmp_path):
    root = tmp_path / "repo"
    freeze = root / "outputs/freeze_demo/run/freeze_run_status.json"
    freeze.parent.mkdir(parents=True)
    freeze.write_text(json.dumps({"freeze_status": "passed"}), encoding="utf-8")
    config = replace(mini_control_plane["config"], repo_root=root, source_path=None)
    fingerprints = IndexBuilder(config)._fingerprints([], [], [], [], [], [root / "outputs"])
    assert "outputs/freeze_demo/run/freeze_run_status.json" in fingerprints
