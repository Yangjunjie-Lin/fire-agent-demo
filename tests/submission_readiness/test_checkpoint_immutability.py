from __future__ import annotations

from pathlib import Path

from scripts.submission.validate_artifact_checksums import CHECKPOINT_EXPECTED, tree_hash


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
