from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Asset:
    asset_id: str
    asset_type: str
    resource_layer: str | None = None
    title: str | None = None
    review_status: str | None = None
    source_path: str | None = None
    source_id: str | None = None
    parent_asset_id: str | None = None
    language: str | None = None
    jurisdiction: str | None = None
    version: str | None = None
    sha256: str | None = None
    content_fingerprint: str | None = None
    formal_eligible: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str | None = None
    updated_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
