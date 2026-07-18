from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.control_planes.resource_refresh.static_update import (
    DEFAULT_STATIC_UPDATE_DIR,
    DEFAULT_UPDATE_CANDIDATES_PATH,
    read_jsonl,
    write_jsonl,
)
DEFAULT_REVIEW_QUEUE_PATH = DEFAULT_STATIC_UPDATE_DIR / "review_queue.jsonl"

REVIEW_STATUSES = {
    "pending",
    "approved",
    "rejected",
    "needs_revision",
    "needs_human_review",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def load_update_candidates(
    path: Path | str = DEFAULT_UPDATE_CANDIDATES_PATH,
) -> list[dict[str, Any]]:
    return read_jsonl(path)


def load_review_queue(
    path: Path | str = DEFAULT_REVIEW_QUEUE_PATH,
) -> list[dict[str, Any]]:
    return read_jsonl(path)


def write_review_queue(
    path: Path | str,
    records: Iterable[dict[str, Any]],
) -> None:
    write_jsonl(path, records)


def deterministic_review(
    candidate: dict[str, Any],
) -> dict[str, Any]:
    return {
        "review_method": "deterministic_rule_prescreen",
        "status": "needs_human_review",
        "confidence_score": 0.5,
        "confidence_level": "medium",
        "uncertainty_flags": [
            "automatic_approval_prohibited",
            "manual_review_required",
        ],
        "review_recommendation": (
            "needs_human_review: deterministic pre-screening never approves "
            "ingestion automatically."
        ),
        "approved_for_ingestion": False,
    }


def build_review_item(
    candidate: dict[str, Any],
    *,
    prescreen: dict[str, Any] | None = None,
) -> dict[str, Any]:
    prescreen = prescreen or deterministic_review(candidate)

    return {
        "review_item_id": f"REV_{candidate.get('candidate_id')}",
        "candidate_id": candidate.get("candidate_id"),
        "source_id": candidate.get("source_id"),
        "title": candidate.get("title"),
        "category": candidate.get("category"),
        "source_url": candidate.get("source_url"),
        "raw_path": candidate.get("raw_path"),
        "parent_source_id": candidate.get("parent_source_id"),
        "source_group": candidate.get("source_group"),
        "discovered_from_metadata": candidate.get("discovered_from_metadata", False),
        "change_status": candidate.get("change_status"),
        "previous_raw_hash": candidate.get("previous_raw_hash"),
        "current_raw_hash": candidate.get("current_raw_hash"),
        "previous_clean_text_hash": candidate.get("previous_clean_text_hash"),
        "current_clean_text_hash": candidate.get("current_clean_text_hash"),
        "created_at": utc_now_iso(),
        "status": "pending",
        "deterministic_prescreen": {
            "review_method": prescreen.get("review_method"),
            "status": prescreen.get("status"),
            "confidence_score": prescreen.get("confidence_score"),
            "confidence_level": prescreen.get("confidence_level"),
            "uncertainty_flags": prescreen.get("uncertainty_flags", []),
            "review_recommendation": prescreen.get("review_recommendation"),
        },
        "human_review": None,
        "approved_for_ingestion": False,
        "auto_ingestion_allowed": False,
        "processed_asset_update_allowed": False,
        "notes": [
            "Deterministic pre-screening cannot approve ingestion.",
            "Human approval sets approved_for_ingestion=true and may trigger the controlled Knowledge-Evidence Context evidence/KG rebuild.",
            "Candidate generation itself does not write Normative Rule / Knowledge-Evidence / Operational State processed assets.",
            "Source approval does not validate each generated KG relation.",
        ],
    }


def build_review_queue(
    candidates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    review_items: list[dict[str, Any]] = []

    for candidate in candidates:
        review_items.append(
            build_review_item(
                candidate,
                prescreen=deterministic_review(candidate),
            )
        )

    return review_items


def merge_review_queue(
    existing_items: list[dict[str, Any]],
    new_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    existing_by_candidate_id = {
        str(item.get("candidate_id")): dict(item)
        for item in existing_items
        if item.get("candidate_id")
    }

    new_candidate_ids = {
        str(item.get("candidate_id"))
        for item in new_items
        if item.get("candidate_id")
    }

    for item in new_items:
        candidate_id = str(item.get("candidate_id") or "")

        if not candidate_id:
            continue

        existing = existing_by_candidate_id.get(candidate_id)

        if not existing:
            existing_by_candidate_id[candidate_id] = {
                **item,
                "stale_in_latest_run": False,
            }
            continue

        human_review = existing.get("human_review")
        status = existing.get("status")

        if human_review or status in {"approved", "rejected", "needs_revision"}:
            existing_by_candidate_id[candidate_id] = {
                **item,
                "status": status,
                "human_review": human_review,
                "approved_for_ingestion": existing.get(
                    "approved_for_ingestion",
                    False,
                ),
                "deterministic_prescreen": existing.get(
                    "deterministic_prescreen"
                )
                or item.get("deterministic_prescreen"),
                "stale_in_latest_run": False,
            }
        else:
            existing_by_candidate_id[candidate_id] = {
                **existing,
                **item,
                "status": "pending",
                "approved_for_ingestion": False,
                "stale_in_latest_run": False,
            }

    for candidate_id, item in existing_by_candidate_id.items():
        if candidate_id not in new_candidate_ids:
            item["stale_in_latest_run"] = True

    return sorted(
        existing_by_candidate_id.values(),
        key=lambda item: str(item.get("candidate_id")),
    )


def summarize_review_queue(
    review_items: list[dict[str, Any]],
    *,
    review_queue_path: Path | str = DEFAULT_REVIEW_QUEUE_PATH,
) -> dict[str, Any]:
    return {
        "stage": "static_update_review_queue_v1",
        "mode": "offline_human_review_queue_generation",
        "candidate_count": len(review_items),
        "review_item_count": len(review_items),
        "pending_count": sum(
            item.get("status") == "pending"
            for item in review_items
        ),
        "approved_count": sum(
            item.get("status") == "approved"
            for item in review_items
        ),
        "rejected_count": sum(
            item.get("status") == "rejected"
            for item in review_items
        ),
        "needs_revision_count": sum(
            item.get("status") == "needs_revision"
            for item in review_items
        ),
        "auto_ingestion_allowed": False,
        "processed_asset_update_allowed": False,
        "review_queue_path": str(review_queue_path),
        "next_stage": "manual_approval_before_future_ingestion",
    }


def generate_review_queue(
    *,
    candidates_path: Path | str = DEFAULT_UPDATE_CANDIDATES_PATH,
    review_queue_path: Path | str = DEFAULT_REVIEW_QUEUE_PATH,
    persist: bool = True,
) -> dict[str, Any]:
    candidates = load_update_candidates(candidates_path)
    new_review_items = build_review_queue(candidates)
    review_items = new_review_items

    if persist:
        existing_items = load_review_queue(review_queue_path)
        review_items = merge_review_queue(existing_items, new_review_items)
        write_review_queue(review_queue_path, review_items)

    return {
        **summarize_review_queue(
            review_items,
            review_queue_path=review_queue_path,
        ),
        "generated_review_item_count": len(new_review_items),
        "merged_review_item_count": len(review_items),
        "review_items": [
            {
                "candidate_id": item.get("candidate_id"),
                "source_id": item.get("source_id"),
                "status": item.get("status"),
                "approved_for_ingestion": item.get("approved_for_ingestion"),
                "prescreen_confidence_level": as_dict(
                    item.get("deterministic_prescreen")
                ).get(
                    "confidence_level"
                ),
            }
            for item in review_items
        ],
    }


def apply_human_review_decision(
    review_items: list[dict[str, Any]],
    *,
    candidate_id: str,
    decision: str,
    reviewer: str,
    review_notes: str | None = None,
) -> list[dict[str, Any]]:
    if decision not in {"approved", "rejected", "needs_revision"}:
        raise ValueError(
            "decision must be one of: approved, rejected, needs_revision"
        )

    updated: list[dict[str, Any]] = []
    matched = False

    for item in review_items:
        item = dict(item)

        if item.get("candidate_id") == candidate_id:
            matched = True
            item["status"] = decision
            item["human_review"] = {
                "reviewer": reviewer,
                "decision": decision,
                "review_notes": review_notes or "",
                "reviewed_at": utc_now_iso(),
            }
            item["approved_for_ingestion"] = decision == "approved"

        updated.append(item)

    if not matched:
        raise KeyError(f"candidate_id not found in review queue: {candidate_id}")

    return updated


def update_review_queue_decision(
    *,
    review_queue_path: Path | str = DEFAULT_REVIEW_QUEUE_PATH,
    candidate_id: str,
    decision: str,
    reviewer: str,
    review_notes: str | None = None,
) -> dict[str, Any]:
    review_items = load_review_queue(review_queue_path)

    updated_items = apply_human_review_decision(
        review_items,
        candidate_id=candidate_id,
        decision=decision,
        reviewer=reviewer,
        review_notes=review_notes,
    )

    write_review_queue(review_queue_path, updated_items)

    return summarize_review_queue(
        updated_items,
        review_queue_path=review_queue_path,
    )
