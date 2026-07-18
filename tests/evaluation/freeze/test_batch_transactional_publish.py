"""Batch transactional publish tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fire_agent_demo.control_planes.evaluation.freeze.publish_validator import (
    PublishMapping,
    _digest_path,
    transactional_publish_batch,
)


def _write_tree(base: Path, rel: str, content: str = "payload") -> Path:
    path = base / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".json":
        if content == "payload":
            path.write_text(json.dumps({"ok": True}), encoding="utf-8")
        else:
            path.write_text(content, encoding="utf-8")
    elif path.suffix:
        path.write_text(content, encoding="utf-8")
    else:
        path.mkdir(parents=True, exist_ok=True)
        (path / ".keep").write_text(content, encoding="utf-8")
    return path


def test_batch_publish_all_required_success(tmp_path: Path):
    src_root = tmp_path / "staging"
    dest_root = tmp_path / "formal"
    mappings = []
    digests_before = []
    for idx in range(3):
        src = _write_tree(src_root, f"bundle_{idx}", f"v{idx}")
        dest = dest_root / f"bundle_{idx}"
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "old.txt").write_text("old", encoding="utf-8")
        digests_before.append(_digest_path(dest))
        mappings.append(PublishMapping(source=src, destination=dest, required=True))

    report = transactional_publish_batch(mappings, use_lock=False)
    assert report["publish_status"] == "passed"
    assert report["swapped_count"] == 3
    assert report["validated_count"] == 3
    assert report["formal_artifacts_modified"] is True
    for idx in range(3):
        dest = dest_root / f"bundle_{idx}"
        assert (dest / ".keep").read_text(encoding="utf-8") == f"v{idx}"
        assert _digest_path(dest) != digests_before[idx]


def test_required_source_missing_fails_preflight(tmp_path: Path):
    dest = tmp_path / "formal" / "missing"
    dest.mkdir(parents=True)
    (dest / "keep.txt").write_text("keep", encoding="utf-8")
    before = _digest_path(dest)
    report = transactional_publish_batch(
        [
            PublishMapping(
                source=tmp_path / "staging" / "missing",
                destination=dest,
                required=True,
            )
        ],
        use_lock=False,
    )
    assert report["publish_status"] == "failed_preflight"
    assert "required source missing" in " ".join(report["errors"])
    assert _digest_path(dest) == before


def test_optional_source_missing_is_skipped(tmp_path: Path):
    src = _write_tree(tmp_path / "staging", "required", "ok")
    dest_required = tmp_path / "formal" / "required"
    dest_optional = tmp_path / "formal" / "optional"
    report = transactional_publish_batch(
        [
            PublishMapping(source=src, destination=dest_required, required=True),
            PublishMapping(
                source=tmp_path / "staging" / "optional_missing",
                destination=dest_optional,
                required=False,
            ),
        ]
    )
    assert report["publish_status"] == "passed"
    assert (dest_required / ".keep").read_text(encoding="utf-8") == "ok"
    assert not dest_optional.exists()
    optional_item = report["items"][1]
    assert optional_item["publish_status"] == "skipped_optional_source"


def test_temp_validation_failure_rolls_back_entire_batch(tmp_path: Path):
    src_root = tmp_path / "staging"
    dest_root = tmp_path / "formal"
    src_a = _write_tree(src_root, "a", "a")
    src_b = _write_tree(src_root, "b", "b")
    dest_a = dest_root / "a"
    dest_b = dest_root / "b"
    dest_a.mkdir(parents=True)
    dest_b.mkdir(parents=True)
    (dest_a / "old.txt").write_text("old-a", encoding="utf-8")
    (dest_b / "old.txt").write_text("old-b", encoding="utf-8")
    before_a = _digest_path(dest_a)
    before_b = _digest_path(dest_b)

    calls = {"n": 0}

    def validate_temp(path: Path) -> list[str]:
        calls["n"] += 1
        if calls["n"] == 2:
            return ["forced temp validation failure"]
        return []

    report = transactional_publish_batch(
        [
            PublishMapping(source=src_a, destination=dest_a, required=True),
            PublishMapping(source=src_b, destination=dest_b, required=True),
        ],
        validate_temp=validate_temp,
        use_lock=False,
    )
    assert report["publish_status"] in {"failed_preflight", "preparation_failed"}
    assert _digest_path(dest_a) == before_a
    assert _digest_path(dest_b) == before_b


def test_post_validation_failure_rolls_back_all_destinations(tmp_path: Path):
    src_root = tmp_path / "staging"
    dest_root = tmp_path / "formal"
    src_a = _write_tree(src_root, "a", "a")
    src_b = _write_tree(src_root, "b", "b")
    dest_a = dest_root / "a"
    dest_b = dest_root / "b"
    dest_a.mkdir(parents=True)
    dest_b.mkdir(parents=True)
    (dest_a / "old.txt").write_text("old-a", encoding="utf-8")
    (dest_b / "old.txt").write_text("old-b", encoding="utf-8")
    before_a = _digest_path(dest_a)
    before_b = _digest_path(dest_b)

    def validate_dest(path: Path) -> list[str]:
        if path.name == "b":
            return ["forced destination validation failure"]
        return []

    report = transactional_publish_batch(
        [
            PublishMapping(source=src_a, destination=dest_a, required=True),
            PublishMapping(source=src_b, destination=dest_b, required=True),
        ],
        validate_dest=validate_dest,
        use_lock=False,
    )
    assert report["publish_status"] == "rolled_back"
    assert report["rollback_completed"] is True
    assert _digest_path(dest_a) == before_a
    assert _digest_path(dest_b) == before_b


def test_second_swap_failure_rolls_back_first_destination(tmp_path: Path, monkeypatch):
    src_root = tmp_path / "staging"
    dest_root = tmp_path / "formal"
    src_a = _write_tree(src_root, "a", "a")
    src_b = _write_tree(src_root, "b", "b")
    dest_a = dest_root / "a"
    dest_b = dest_root / "b"
    dest_a.mkdir(parents=True)
    dest_b.mkdir(parents=True)
    (dest_a / "old.txt").write_text("old-a", encoding="utf-8")
    (dest_b / "old.txt").write_text("old-b", encoding="utf-8")
    before_a = _digest_path(dest_a)
    before_b = _digest_path(dest_b)

    rename_calls = {"n": 0}
    real_rename = Path.rename

    def guarded_rename(self, target):
        rename_calls["n"] += 1
        if rename_calls["n"] == 4:
            raise OSError("forced swap failure")
        return real_rename(self, target)

    monkeypatch.setattr(Path, "rename", guarded_rename)

    report = transactional_publish_batch(
        [
            PublishMapping(source=src_a, destination=dest_a, required=True),
            PublishMapping(source=src_b, destination=dest_b, required=True),
        ]
    )
    assert report["publish_status"] in {"rolled_back", "rollback_failed"}
    assert report["rollback_attempted"] is True
    assert _digest_path(dest_a) == before_a
    assert _digest_path(dest_b) == before_b


def test_batch_atomicity_checksums_unchanged_on_prepare_failure(tmp_path: Path):
    src_root = tmp_path / "staging"
    dest_root = tmp_path / "formal"
    mappings = []
    digests_before = []
    for idx in range(3):
        src = _write_tree(src_root, f"bundle_{idx}", f"v{idx}")
        dest = dest_root / f"bundle_{idx}"
        dest.mkdir(parents=True)
        (dest / "old.txt").write_text("old", encoding="utf-8")
        digests_before.append(_digest_path(dest))
        mappings.append(PublishMapping(source=src, destination=dest, required=True))

    calls = {"n": 0}

    def validate_temp(path: Path) -> list[str]:
        calls["n"] += 1
        if calls["n"] == 2:
            return ["forced temp validation failure"]
        return []

    report = transactional_publish_batch(mappings, validate_temp=validate_temp, use_lock=False)
    assert report["publish_status"] == "preparation_failed"
    for idx, digest in enumerate(digests_before):
        assert _digest_path(dest_root / f"bundle_{idx}") == digest
