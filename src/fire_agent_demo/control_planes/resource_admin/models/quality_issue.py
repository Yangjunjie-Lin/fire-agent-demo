from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class QualityIssue:
    issue_id: str
    issue_type: str
    severity: str
    asset_id: str | None
    message: str
    related_asset_id: str | None = None
    status: str = "open"
    details: dict[str, Any] = field(default_factory=dict)
    detected_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
