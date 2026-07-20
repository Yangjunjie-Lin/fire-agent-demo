from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BundleRecord:
    bundle_id: str
    config_path: str
    bundle_config_sha256: str | None = None
    resource_bundle_sha256: str | None = None
    actual_review_status: str | None = None
    formal_resource_eligible: bool = False
    allow_unreviewed_assets: bool = False
    require_triples: bool = False
    manifest: dict[str, Any] = field(default_factory=dict)
