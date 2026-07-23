from __future__ import annotations

from pathlib import Path
import shutil

from scripts.submission.validate_artifact_checksums import (
    CHECKPOINT_EXPECTED,
    TEXT_SUFFIXES,
    tree_hash,
)


ROOT = Path(__file__).resolve().parents[2]
CHECKPOINT = (
    ROOT
    / "research_artifacts"
    / "deepeval_system_comparison_v1"
    / "releases"
    / "real-v1-20260722T043500Z"
)


def test_protected_deepeval_checkpoint_tree_is_immutable() -> None:
    assert tree_hash(CHECKPOINT) == CHECKPOINT_EXPECTED


def test_protected_checkpoint_hash_is_portable_across_line_endings(tmp_path: Path) -> None:
    portable = tmp_path / "checkpoint"
    shutil.copytree(CHECKPOINT, portable)
    for path in portable.rglob("*"):
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            data = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
            path.write_bytes(data)
    assert tree_hash(portable) == CHECKPOINT_EXPECTED

    changed = portable / "checkpoint_status.json"
    changed.write_bytes(changed.read_bytes().replace(b'"status"', b'"state"', 1))
    assert tree_hash(portable) != CHECKPOINT_EXPECTED
