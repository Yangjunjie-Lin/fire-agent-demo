from __future__ import annotations

import json
import os

import pytest

from fire_agent_demo.control_planes.resource_admin.services.review_service import ReviewService


def _service(root):
    return ReviewService(root, allowed_review_queue_paths=("data/processed/static_update/review_queue.jsonl",), write_allowed=True)


def test_outside_and_unconfigured_paths_rejected(tmp_path):
    allowed = tmp_path / "data/processed/static_update/review_queue.jsonl"
    allowed.parent.mkdir(parents=True)
    allowed.write_text("", encoding="utf-8")
    other = tmp_path / "other.jsonl"
    other.write_text("", encoding="utf-8")
    with pytest.raises(PermissionError, match="inside the repository"):
        _service(tmp_path).list(tmp_path.parent / "outside.jsonl")
    with pytest.raises(PermissionError, match="not configured"):
        _service(tmp_path).list(other)


def test_wrong_extension_and_directory_rejected(tmp_path):
    with pytest.raises(PermissionError, match=".jsonl extension"):
        _service(tmp_path).list("data/processed/static_update/review_queue.json")
    directory = tmp_path / "data/processed/static_update/review_queue.jsonl"
    directory.mkdir(parents=True)
    with pytest.raises(PermissionError, match="file, not a directory"):
        _service(tmp_path).list(directory)


def test_symlink_escape_rejected(tmp_path, monkeypatch):
    outside = tmp_path.parent / f"{tmp_path.name}-outside.jsonl"
    outside.write_text(json.dumps({"candidate_id": "X"}) + "\n", encoding="utf-8")
    target = tmp_path / "data/processed/static_update/review_queue.jsonl"
    target.parent.mkdir(parents=True)
    try:
        target.symlink_to(outside)
    except OSError:
        target.write_text(outside.read_text(encoding="utf-8"), encoding="utf-8")
        original = type(target).is_symlink
        monkeypatch.setattr(type(target), "is_symlink", lambda self: True if self == target else original(self))
    with pytest.raises(PermissionError, match="inside the repository|symbolic link"):
        _service(tmp_path).list(target)
