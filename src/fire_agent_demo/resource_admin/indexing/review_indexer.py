from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.foundation.review_queue import load_review_queue
from fire_agent_demo.resource_admin.models import Asset, ReviewRecord


class ReviewIndexer:
    def __init__(self, repo_root: Path):
        self.repo_root = repo_root

    def index(self, paths: Iterable[Path]) -> tuple[list[Asset], list[ReviewRecord], list[dict[str, Any]]]:
        assets, reviews, hints = [], [], []
        for path in sorted({Path(item).resolve() for item in paths}, key=lambda item: item.as_posix()):
            if not path.is_file():
                continue
            for raw in load_review_queue(path):
                review_id = str(raw.get("review_item_id") or f"REV_{raw.get('candidate_id')}")
                human = raw.get("human_review") if isinstance(raw.get("human_review"), dict) else {}
                status = str(raw.get("status") or "pending")
                assets.append(Asset(review_id, "review_item", title=str(raw.get("title") or review_id), review_status=status, source_path=self._relative(path), source_id=str(raw.get("source_id")) if raw.get("source_id") else None, formal_eligible=bool(raw.get("approved_for_ingestion")), metadata=raw))
                reviews.append(ReviewRecord(review_id, str(raw.get("candidate_id")) if raw.get("candidate_id") else None, str(raw.get("source_id")) if raw.get("source_id") else None, status, human.get("reviewer"), human.get("reviewed_at"), human.get("review_notes"), bool(raw.get("approved_for_ingestion")), bool(raw.get("stale_in_latest_run")), raw))
                candidate = raw.get("candidate_id")
                if candidate:
                    assets.append(Asset(str(candidate), "raw_asset", title=str(raw.get("title") or candidate), review_status=status, source_path=str(raw.get("raw_path") or self._relative(path)), source_id=str(raw.get("source_id")) if raw.get("source_id") else None, formal_eligible=bool(raw.get("approved_for_ingestion")), metadata={"candidate_projection": True, **raw}))
                    hints.append({"source": review_id, "type": "REVIEWS", "target": str(candidate), "provenance": {"field": "candidate_id", "path": self._relative(path)}})
        return sorted(assets, key=lambda item: item.asset_id), sorted(reviews, key=lambda item: item.review_item_id), hints

    def _relative(self, path: Path) -> str:
        try: return path.relative_to(self.repo_root).as_posix()
        except ValueError: return path.as_posix()
