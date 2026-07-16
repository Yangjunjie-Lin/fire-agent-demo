from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Relation:
    relation_id: str
    source_asset_id: str
    relation_type: str
    target_asset_id: str
    confidence: float | None = None
    review_status: str | None = None
    provenance: dict[str, Any] = field(default_factory=dict)
    created_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
