from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.control_planes.resource_refresh.review_queue import load_review_queue
from fire_agent_demo.control_planes.resource_admin.models import Asset, ReviewRecord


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
                reviewer = str(human.get("reviewer") or "").strip()
                decision = str(human.get("decision") or status or "").strip()
                if reviewer and candidate:
                    normalized = " ".join(reviewer.casefold().split())
                    reviewer_id = "reviewer:" + hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]
                    decision_key = f"{review_id}:{decision}:{human.get('reviewed_at') or ''}"
                    decision_id = "review-decision:" + hashlib.sha256(decision_key.encode("utf-8")).hexdigest()[:24]
                    assets.append(Asset(
                        reviewer_id, "reviewer", title=reviewer,
                        review_status="recorded", source_path=self._relative(path),
                        content_fingerprint=hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
                        metadata={"reviewer": reviewer, "identity_inference_performed": False},
                    ))
                    assets.append(Asset(
                        decision_id, "review_decision", title=decision,
                        review_status=decision, source_path=self._relative(path),
                        parent_asset_id=review_id,
                        content_fingerprint=hashlib.sha256(decision_key.encode("utf-8")).hexdigest(),
                        formal_eligible=decision == "approved",
                        metadata={
                            "decision": decision,
                            "reviewed_at": human.get("reviewed_at"),
                            "review_notes": human.get("review_notes") or "",
                        },
                    ))
                    provenance = {"path": self._relative(path), "field": "human_review"}
                    hints.extend([
                        {"source": review_id, "type": "DECIDED_BY", "target": reviewer_id, "provenance": provenance},
                        {"source": review_id, "type": "PRODUCES", "target": decision_id, "provenance": provenance},
                        {"source": decision_id, "type": "APPLIES_TO", "target": str(candidate), "provenance": provenance},
                    ])
        deduped_assets = {item.asset_id: item for item in assets}
        return sorted(deduped_assets.values(), key=lambda item: item.asset_id), sorted(reviews, key=lambda item: item.review_item_id), hints

    def _relative(self, path: Path) -> str:
        try: return path.relative_to(self.repo_root).as_posix()
        except ValueError: return path.as_posix()
