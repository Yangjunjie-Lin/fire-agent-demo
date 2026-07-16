from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class IndexBuildResult:
    build_id: str
    source_tree_sha: str
    resource_admin_index_sha256: str
    asset_count: int
    relation_count: int
    quality_issue_count: int
    source_fingerprints: dict[str, str] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    database_path: str | None = None
    build_mode: str = "full_deterministic_rebuild"
    existing_index_reused: bool = False
    ephemeral_index: bool = False
    reusable_by_later_processes: bool = True

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["warnings"] = list(self.warnings)
        return payload
