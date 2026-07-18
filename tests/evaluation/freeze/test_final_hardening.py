"""Final infrastructure hardening tests."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from fire_agent_demo.control_planes.evaluation.freeze.publish_lock import (
    acquire_publish_lock,
    release_publish_lock,
)
from fire_agent_demo.control_planes.evaluation.freeze.publish_validator import (
    PublishMapping,
    PublishItemState,
    cleanup_backups,
    digest_path,
    transactional_publish_batch,
)
from fire_agent_demo.control_planes.evaluation.resource_experiments.effective_contract import (
    RequiredLayersConfig,
    validate_effective_experiment_contract,
)
from fire_agent_demo.shared.resources.disabled_resources import normalize_disabled_resources


def _write_dir(base: Path, name: str, content: str = "payload") -> Path:
    path = base / name
    path.mkdir(parents=True, exist_ok=True)
    (path / ".keep").write_text(content, encoding="utf-8")
    return path


def test_cleanup_failure_returns_passed_with_cleanup_warning(tmp_path: Path):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    dest.mkdir(parents=True)
    (dest / "old.txt").write_text("old", encoding="utf-8")

    with patch(
        "fire_agent_demo.control_planes.evaluation.freeze.publish_validator._remove_path",
        side_effect=OSError("forced cleanup failure"),
    ):
        report = transactional_publish_batch(
            [PublishMapping(source=src, destination=dest, required=True)],
            use_lock=False,
        )

    assert report["publish_status"] == "passed_with_cleanup_warning"
    assert report["publish_completed"] is True
    assert report["formal_artifacts_modified"] is True
    assert report["cleanup_warning"] is True
    assert (dest / ".keep").read_text(encoding="utf-8") == "v1"


def test_publish_lock_blocks_second_transaction(tmp_path: Path):
    lock_path = tmp_path / "outputs" / ".fireagent_freeze_publish.lock"
    first = acquire_publish_lock(
        lock_path=lock_path,
        transaction_id="tx1",
        source_commit_sha="abc1234",
    )
    second = acquire_publish_lock(
        lock_path=lock_path,
        transaction_id="tx2",
        source_commit_sha="abc1234",
    )
    assert first.acquired is True
    assert second.acquired is False
    release = release_publish_lock(lock_path=lock_path, transaction_id="tx1")
    assert release.released is True


def test_destination_parent_child_overlap_rejected(tmp_path: Path):
    src_parent = _write_dir(tmp_path / "staging", "paper", "p")
    src_child = _write_dir(tmp_path / "staging" / "paper", "reports", "r")
    dest_parent = tmp_path / "formal" / "paper"
    dest_child = dest_parent / "reports"
    report = transactional_publish_batch(
        [
            PublishMapping(source=src_parent, destination=dest_parent, required=True),
            PublishMapping(source=src_child, destination=dest_child, required=True),
        ],
        use_lock=False,
    )
    assert report["publish_status"] == "failed_preflight"
    assert any("overlap" in err for err in report["errors"])


def test_digest_mismatch_on_destination_triggers_rollback(tmp_path: Path, monkeypatch):
    src = _write_dir(tmp_path / "staging", "bundle", "v1")
    dest = tmp_path / "formal" / "bundle"
    dest.mkdir(parents=True)
    (dest / "old.txt").write_text("old", encoding="utf-8")
    before = digest_path(dest)

    real_digest = digest_path

    def fake_digest(path: Path) -> str:
        if path == dest:
            return "deadbeef" * 8
        return real_digest(path)

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.freeze.publish_validator.digest_path",
        fake_digest,
    )
    report = transactional_publish_batch(
        [PublishMapping(source=src, destination=dest, required=True)],
        use_lock=False,
    )
    assert report["publish_status"] == "rolled_back"
    assert digest_path(dest) == before


def test_disabled_resource_aliases_normalize_equivalently():
    variants = [
        ["Normative Rule Context"],
        ["4a"],
        ["rules"],
        ["rule-layer"],
        [" rule_layer "],
        ["4a", "4a"],
    ]
    expected = normalize_disabled_resources(["rules"])
    for variant in variants:
        assert normalize_disabled_resources(variant) == expected


def test_unknown_disabled_token_rejected():
    with pytest.raises(Exception, match="unsupported disabled resource token"):
        normalize_disabled_resources(["unknown_layer"])


def test_effective_contract_missing_triples_fails():
    class _Exp:
        raw = {"required_layers": {"kg_triples": True}}

    class _Cfg:
        class rule_layer:
            enabled = True

        class knowledge_layer:
            enabled = True
            require_triples = True

        class dynamic_layer:
            enabled = False

    result = validate_effective_experiment_contract(
        experiment=_Exp(),
        resource_config=_Cfg(),
        effective_manifest={
            "resource_formal_eligible": True,
            "effective_rule_count": 1,
            "effective_evidence_chunk_count": 1,
            "effective_triple_count": 0,
            "dynamic_snapshot_suppressed": False,
            "real_world_execution_allowed": False,
        },
        formal_gate_passed=True,
        formal_mode=True,
    )
    assert result.passed is False
    assert "missing_required_kg_triples" in result.reasons
    assert result.resource_formal_eligible is True
    assert result.experiment_formal_eligible is False


def test_cleanup_backups_retries_and_reports(tmp_path: Path):
    backup = tmp_path / ".bundle.publish_bak_tx123"
    backup.mkdir()
    (backup / "old.txt").write_text("old", encoding="utf-8")
    state = PublishItemState(
        mapping=PublishMapping(source=tmp_path / "s", destination=tmp_path / "d"),
        backup_path=backup,
        transaction_id="tx123",
        destination_swapped=True,
    )
    with patch(
        "fire_agent_demo.control_planes.evaluation.freeze.publish_validator._remove_path",
        side_effect=OSError("denied"),
    ):
        ok, errors = cleanup_backups([state], transaction_id="tx123", retries=2)
    assert ok is False
    assert errors
    assert backup.exists()
