from __future__ import annotations

import shutil
from dataclasses import replace

import pytest

from fire_agent_demo.control_planes.resource_admin.indexing.index_builder import IndexBuilder


def _fresh(mini_control_plane, tmp_path, **index_values):
    root = tmp_path / "repo"
    shutil.copytree(mini_control_plane["root"], root)
    database = root / "fresh.sqlite3"
    index = replace(mini_control_plane["config"].index, database_path=str(database), **index_values)
    return replace(mini_control_plane["config"], repo_root=root, index=index, source_path=None)


def test_rebuild_by_default_is_honored(mini_control_plane, tmp_path):
    disabled = _fresh(mini_control_plane, tmp_path, rebuild_by_default=False)
    with pytest.raises(FileNotFoundError, match="--rebuild explicitly"):
        IndexBuilder(disabled).build()
    enabled = replace(disabled, index=replace(disabled.index, rebuild_by_default=True))
    assert IndexBuilder(enabled).build().build_mode == "full_deterministic_rebuild"


def test_verify_source_fingerprints_can_explicitly_disable_check(mini_control_plane, tmp_path):
    config = _fresh(mini_control_plane, tmp_path, rebuild_by_default=False, verify_source_fingerprints=False)
    IndexBuilder(config).build(rebuild=True)
    source = config.repo_root / "data/processed/4A_cag_rules/stable_rules.jsonl"
    source.write_text(source.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    result = IndexBuilder(config).build()
    assert result.build_mode == "existing_index_reused_unverified"


def test_no_cache_is_ephemeral_and_not_reusable(mini_control_plane, tmp_path):
    config = _fresh(mini_control_plane, tmp_path, rebuild_by_default=False)
    result = IndexBuilder(config).build(rebuild=True, no_cache=True)
    assert result.ephemeral_index is True
    assert result.reusable_by_later_processes is False
    assert result.database_path is None
    assert not config.database_path.exists()
