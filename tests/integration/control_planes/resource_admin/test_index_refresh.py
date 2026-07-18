from __future__ import annotations

import shutil
from dataclasses import replace

import pytest

from fire_agent_demo.control_planes.resource_admin.indexing.index_builder import IndexBuilder


def _copy_config(mini_control_plane, tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(mini_control_plane["root"], root)
    return replace(mini_control_plane["config"], repo_root=root, source_path=None)


def test_default_reuses_unchanged_and_detects_source_change(mini_control_plane, tmp_path):
    config = _copy_config(mini_control_plane, tmp_path)
    reused = IndexBuilder(config).build()
    assert reused.existing_index_reused is True
    assert reused.build_mode == "existing_index_reused"
    source = config.repo_root / "data/processed/4A_cag_rules/stable_rules.jsonl"
    source.write_text(source.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="sources changed"):
        IndexBuilder(config).build()


def test_refresh_only_rebuilds_when_sources_change(mini_control_plane, tmp_path):
    config = _copy_config(mini_control_plane, tmp_path)
    unchanged = IndexBuilder(config).build(refresh=True)
    assert unchanged.build_mode == "refresh_no_changes"
    assert unchanged.existing_index_reused is True
    source = config.repo_root / "data/processed/4A_cag_rules/stable_rules.jsonl"
    source.write_text(source.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    changed = IndexBuilder(config).build(refresh=True)
    assert changed.build_mode == "full_deterministic_refresh"
    assert changed.existing_index_reused is False


def test_rebuild_clears_and_rebuilds_after_database_deletion(mini_control_plane, tmp_path):
    config = _copy_config(mini_control_plane, tmp_path)
    config.database_path.unlink()
    result = IndexBuilder(config).build(rebuild=True)
    assert result.build_mode == "full_deterministic_rebuild"
    assert config.database_path.is_file()
