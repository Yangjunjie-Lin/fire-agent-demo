"""Transactional publish + rollback for validated freeze staging trees."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fire_agent_demo.evaluation.fireagent_bench.core.artifact_paths import REPO_ROOT
from fire_agent_demo.evaluation.freeze.publish_validator import (
    default_publish_map,
    transactional_publish,
    write_publish_status,
)


def atomic_publish(
    staging_root: Path,
    mappings: list[tuple[Path, Path]] | None = None,
    *,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Transactionally publish validated staging artifacts (rename + backup).

    Never uses ``rmtree(dest) + copytree(src, dest)`` as the primary publish path.
    """
    resolved = mappings if mappings is not None else default_publish_map(repo_root, staging_root)
    report = transactional_publish(resolved)
    write_publish_status(staging_root / "publish_status.json", report)
    return report
