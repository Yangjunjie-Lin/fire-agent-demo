"""Transactional publish + rollback for validated freeze staging trees."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import REPO_ROOT
from fire_agent_demo.control_planes.evaluation.freeze.preflight import git_sha
from fire_agent_demo.control_planes.evaluation.freeze.publish_validator import (
    default_publish_map,
    normalize_publish_mappings,
    transactional_publish_batch,
    write_publish_status,
)


def atomic_publish(
    staging_root: Path,
    mappings: list | None = None,
    *,
    repo_root: Path = REPO_ROOT,
    source_commit_sha: str | None = None,
    transaction_id: str | None = None,
) -> dict[str, Any]:
    """Transactionally publish validated staging artifacts as one batch."""
    resolved = (
        normalize_publish_mappings(mappings)
        if mappings is not None
        else default_publish_map(repo_root, staging_root)
    )
    commit_sha = source_commit_sha or git_sha(repo_root=repo_root)
    report = transactional_publish_batch(
        resolved,
        repo_root=repo_root,
        source_commit_sha=commit_sha,
        use_lock=True,
        transaction_id=transaction_id,
    )
    write_publish_status(staging_root / "publish_status.json", report)
    return report
