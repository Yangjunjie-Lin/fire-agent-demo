from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ReviewRecord:
    review_item_id: str
    candidate_id: str | None = None
    source_id: str | None = None
    status: str | None = None
    reviewer: str | None = None
    reviewed_at: str | None = None
    review_notes: str | None = None
    approved_for_ingestion: bool = False
    stale_in_latest_run: bool = False
    raw: dict[str, Any] = field(default_factory=dict)
