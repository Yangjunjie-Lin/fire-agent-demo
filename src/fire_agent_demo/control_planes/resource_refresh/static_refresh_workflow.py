from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.control_planes.resource_refresh.ingestion_plan import (
    DEFAULT_INGESTION_PLAN_PATH,
    DEFAULT_INGESTION_PLAN_REPORT_PATH,
    generate_approved_ingestion_plan,
)
from fire_agent_demo.control_planes.resource_refresh.review_queue import (
    DEFAULT_REVIEW_QUEUE_PATH,
    generate_review_queue,
    load_review_queue,
    update_review_queue_decision,
)
from fire_agent_demo.control_planes.resource_refresh.static_update import (
    DEFAULT_UPDATE_CANDIDATES_PATH,
    DEFAULT_WATCHLIST_PATH,
    load_static_watchlist,
    read_jsonl,
    run_static_update_sampling,
    write_json,
    write_jsonl,
)
from fire_agent_demo.shared.paths import REPO_ROOT


SCRAPER_PROJECT_DIR = REPO_ROOT / "scrapers" / "fire_scraper"

DEFAULT_AUDIT_LOG_PATH = REPO_ROOT / "data" / "runtime" / "audit" / "static_knowledge_refresh_audit.jsonl"
DEFAULT_APPROVED_PROCESSED_DIR = REPO_ROOT / "data" / "processed" / "static_knowledge_refresh"
DEFAULT_APPROVED_ITEMS_PATH = DEFAULT_APPROVED_PROCESSED_DIR / "approved_items.jsonl"
DEFAULT_APPROVED_MANIFEST_PATH = DEFAULT_APPROVED_PROCESSED_DIR / "manifest.json"

ACTION_ALIASES = {
    "一键": "refresh",
    "一键刷新": "refresh",
    "刷新": "refresh",
    "抓取": "refresh",
    "待审核": "pending",
    "列表": "pending",
    "同意": "approve",
    "批准": "approve",
    "拒绝": "reject",
    "驳回": "reject",
}

CATEGORY_ALIASES = {
    "law": "regulation",
    "laws": "regulation",
    "reg": "regulation",
    "regulation": "regulation",
    "regulations": "regulation",
    "法规": "regulation",
    "规则": "regulation",
    "event": "case",
    "events": "case",
    "case": "case",
    "cases": "case",
    "事故": "case",
    "事件": "case",
    "sop": "sop",
    "预案": "sop",
}


class StaticRefreshError(RuntimeError):
    """Raised when a controlled static refresh action cannot be completed."""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_action(action: str | None) -> str:
    value = (action or "refresh").strip()
    return ACTION_ALIASES.get(value, value)


def normalize_categories(categories: Iterable[str] | None) -> list[str] | None:
    if not categories:
        return None

    normalized: list[str] = []
    for item in categories:
        for token in str(item).replace("，", ",").split(","):
            token = token.strip()
            if token:
                normalized.append(CATEGORY_ALIASES.get(token, token))

    return sorted(set(normalized)) or None


def append_jsonl(path: Path | str, record: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def append_audit_event(
    *,
    action: str,
    status: str,
    summary: dict[str, Any],
    audit_log_path: Path | str = DEFAULT_AUDIT_LOG_PATH,
) -> dict[str, Any]:
    event = {
        "audit_event_id": f"AUDIT_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}",
        "stage": "static_knowledge_refresh_audit_v1",
        "action": action,
        "status": status,
        "created_at": utc_now_iso(),
        "summary": summary,
    }
    append_jsonl(audit_log_path, event)
    return event


def selected_watchlist_items(
    *,
    watchlist_path: Path | str = DEFAULT_WATCHLIST_PATH,
    categories: Iterable[str] | None = None,
    spiders: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    watchlist = load_static_watchlist(watchlist_path)
    normalized_categories = normalize_categories(categories)
    spider_set = {str(item) for item in spiders or [] if str(item).strip()}

    output: list[dict[str, Any]] = []
    for item in watchlist:
        if normalized_categories and item.get("category") not in normalized_categories:
            continue
        if spider_set and item.get("spider_name") not in spider_set:
            continue
        output.append(item)
    return output


def spider_names_from_watchlist(items: list[dict[str, Any]]) -> list[str]:
    return sorted({str(item.get("spider_name")) for item in items if item.get("spider_name")})


def run_scrapy_spider(spider_name: str, *, timeout_seconds: int = 180) -> dict[str, Any]:
    if not SCRAPER_PROJECT_DIR.exists():
        return {
            "spider_name": spider_name,
            "status": "error",
            "returncode": None,
            "error": f"Scrapy project directory not found: {SCRAPER_PROJECT_DIR}",
        }

    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(
        [sys.executable, "-m", "scrapy", "crawl", spider_name],
        cwd=SCRAPER_PROJECT_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
        env=env,
        check=False,
    )
    return {
        "spider_name": spider_name,
        "status": "completed" if completed.returncode == 0 else "error",
        "returncode": completed.returncode,
        "stdout_tail": completed.stdout[-3000:],
        "stderr_tail": completed.stderr[-3000:],
    }


def run_selected_crawlers(
    *,
    watchlist_path: Path | str = DEFAULT_WATCHLIST_PATH,
    categories: Iterable[str] | None = None,
    spiders: Iterable[str] | None = None,
    timeout_seconds: int = 180,
) -> dict[str, Any]:
    selected_items = selected_watchlist_items(
        watchlist_path=watchlist_path,
        categories=categories,
        spiders=spiders,
    )
    selected_spiders = spider_names_from_watchlist(selected_items)
    results = [run_scrapy_spider(name, timeout_seconds=timeout_seconds) for name in selected_spiders]
    failed = [item for item in results if item.get("status") != "completed"]
    return {
        "stage": "static_refresh_crawler_run_v1",
        "selected_source_count": len(selected_items),
        "selected_spiders": selected_spiders,
        "crawler_results": results,
        "failed_spider_count": len(failed),
        "status": "completed" if not failed else "completed_with_errors",
    }


def summarize_review_items(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "review_item_count": len(items),
        "pending_count": sum(item.get("status") == "pending" for item in items),
        "approved_count": sum(item.get("status") == "approved" for item in items),
        "rejected_count": sum(item.get("status") == "rejected" for item in items),
        "needs_revision_count": sum(item.get("status") == "needs_revision" for item in items),
    }


def review_item_preview(item: dict[str, Any]) -> dict[str, Any]:
    prescreen = (
        item.get("deterministic_prescreen")
        if isinstance(item.get("deterministic_prescreen"), dict)
        else {}
    )
    return {
        "candidate_id": item.get("candidate_id"),
        "source_id": item.get("source_id"),
        "title": item.get("title"),
        "category": item.get("category"),
        "source_url": item.get("source_url"),
        "status": item.get("status"),
        "change_status": item.get("change_status"),
        "parent_source_id": item.get("parent_source_id"),
        "source_group": item.get("source_group"),
        "discovered_from_metadata": item.get("discovered_from_metadata"),
        "approved_for_ingestion": item.get("approved_for_ingestion"),
        "prescreen_confidence_level": prescreen.get("confidence_level"),
        "prescreen_recommendation": prescreen.get("review_recommendation"),
    }


def list_review_items(
    *,
    review_queue_path: Path | str = DEFAULT_REVIEW_QUEUE_PATH,
    status: str | None = "pending",
    category: str | None = None,
    audit_log_path: Path | str = DEFAULT_AUDIT_LOG_PATH,
    persist_audit: bool = True,
) -> dict[str, Any]:
    items = load_review_queue(review_queue_path)
    if status:
        items = [item for item in items if item.get("status") == status]
    if category:
        normalized = normalize_categories([category])
        if normalized:
            items = [item for item in items if item.get("category") in normalized]

    result = {
        "stage": "static_refresh_review_list_v1",
        "mode": "pending_review_listing",
        "review_queue_path": str(review_queue_path),
        "status_filter": status,
        "category_filter": category,
        "summary": summarize_review_items(items),
        "items": [review_item_preview(item) for item in items],
        "next_actions": ["approve", "reject"],
    }
    if persist_audit:
        append_audit_event(action="pending", status="completed", summary=result, audit_log_path=audit_log_path)
    return result


def find_review_item(review_items: list[dict[str, Any]], candidate_id: str) -> dict[str, Any]:
    for item in review_items:
        if item.get("candidate_id") == candidate_id:
            return item
    raise StaticRefreshError(f"candidate_id not found in review queue: {candidate_id}")


def merge_by_candidate_id(existing: list[dict[str, Any]], new_item: dict[str, Any]) -> list[dict[str, Any]]:
    output = {str(item.get("candidate_id")): dict(item) for item in existing if item.get("candidate_id")}
    candidate_id = str(new_item.get("candidate_id") or "")
    if not candidate_id:
        raise StaticRefreshError("approved item missing candidate_id")
    output[candidate_id] = dict(new_item)
    return sorted(output.values(), key=lambda item: str(item.get("candidate_id")))


def write_approved_processed_item(
    review_item: dict[str, Any],
    *,
    approved_items_path: Path | str = DEFAULT_APPROVED_ITEMS_PATH,
    manifest_path: Path | str = DEFAULT_APPROVED_MANIFEST_PATH,
) -> dict[str, Any]:
    approved_items_path = Path(approved_items_path)
    manifest_path = Path(manifest_path)
    processed_record = {
        "record_type": "human_approved_static_knowledge_candidate_v1",
        "written_at": utc_now_iso(),
        "candidate_id": review_item.get("candidate_id"),
        "source_id": review_item.get("source_id"),
        "title": review_item.get("title"),
        "category": review_item.get("category"),
        "source_url": review_item.get("source_url"),
        "raw_path": review_item.get("raw_path"),
        "parent_source_id": review_item.get("parent_source_id"),
        "source_group": review_item.get("source_group"),
        "discovered_from_metadata": review_item.get("discovered_from_metadata"),
        "change_status": review_item.get("change_status"),
        "previous_raw_hash": review_item.get("previous_raw_hash"),
        "current_raw_hash": review_item.get("current_raw_hash"),
        "previous_clean_text_hash": review_item.get("previous_clean_text_hash"),
        "current_clean_text_hash": review_item.get("current_clean_text_hash"),
        "human_review": review_item.get("human_review"),
        "deterministic_prescreen": review_item.get("deterministic_prescreen"),
        "approved_for_ingestion": True,
        "processed_scope": "approval_manifest_only",
        "notes": [
            "This record means the update candidate was approved by a human reviewer.",
            "The approval workflow may now consume this manifest to rebuild Knowledge-Evidence Context evidence and candidate KG triples.",
            "Source approval does not semantically validate every extracted entity or triple.",
        ],
    }
    existing = read_jsonl(approved_items_path)
    merged = merge_by_candidate_id(existing, processed_record)
    write_jsonl(approved_items_path, merged)

    manifest = {
        "stage": "processed_static_refresh_approval_manifest_v1",
        "updated_at": utc_now_iso(),
        "approved_item_count": len(merged),
        "approved_items_path": str(approved_items_path),
        "processed_scope": "approval_manifest_only",
        "actual_4a_4b_rebuild_performed": False,
        "actual_graphrag_rebuild_performed": False,
    }
    write_json(manifest_path, manifest)
    return {
        "approved_items_path": str(approved_items_path),
        "manifest_path": str(manifest_path),
        "approved_item_count": len(merged),
        "processed_record": review_item_preview(processed_record),
    }


def refresh_static_knowledge(
    *,
    crawl: bool = True,
    categories: Iterable[str] | None = None,
    spiders: Iterable[str] | None = None,
    persist: bool = True,
    timeout_seconds: int = 180,
    audit_log_path: Path | str = DEFAULT_AUDIT_LOG_PATH,
) -> dict[str, Any]:
    crawler_summary: dict[str, Any] = {
        "stage": "static_refresh_crawler_run_v1",
        "status": "skipped",
        "selected_spiders": [],
        "crawler_results": [],
    }
    if crawl:
        crawler_summary = run_selected_crawlers(
            categories=categories,
            spiders=spiders,
            timeout_seconds=timeout_seconds,
        )

    sampling_summary = run_static_update_sampling(
        categories=normalize_categories(categories),
        spiders=spiders,
        persist=persist,
    )
    review_summary = generate_review_queue(persist=persist)
    result = {
        "stage": "controlled_static_knowledge_refresh_workflow_v1",
        "action": "refresh",
        "crawl_requested": crawl,
        "persist": persist,
        "review_prescreen_mode": "deterministic",
        "crawler_summary": crawler_summary,
        "sampling_summary": sampling_summary,
        "review_queue_summary": {
            key: review_summary.get(key)
            for key in (
                "candidate_count",
                "review_item_count",
                "pending_count",
                "approved_count",
                "rejected_count",
                "needs_revision_count",
                "review_queue_path",
                "generated_review_item_count",
                "merged_review_item_count",
            )
        },
        "paths": {
            "update_candidates_path": str(DEFAULT_UPDATE_CANDIDATES_PATH),
            "review_queue_path": str(DEFAULT_REVIEW_QUEUE_PATH),
            "audit_log_path": str(audit_log_path),
        },
        "safety_boundary": {
            "auto_ingestion_allowed": False,
            "processed_asset_update_allowed": False,
            "approve_required_before_processed_manifest": True,
        },
        "next_actions": ["pending", "approve", "reject"],
    }
    if persist:
        append_audit_event(action="refresh", status="completed", summary=result, audit_log_path=audit_log_path)
    return result


def decide_review_item(
    *,
    candidate_id: str,
    decision: str,
    reviewer: str,
    review_notes: str | None = None,
    review_queue_path: Path | str = DEFAULT_REVIEW_QUEUE_PATH,
    audit_log_path: Path | str = DEFAULT_AUDIT_LOG_PATH,
    approved_items_path: Path | str = DEFAULT_APPROVED_ITEMS_PATH,
    approved_manifest_path: Path | str = DEFAULT_APPROVED_MANIFEST_PATH,
    ingestion_plan_path: Path | str = DEFAULT_INGESTION_PLAN_PATH,
    ingestion_plan_report_path: Path | str = DEFAULT_INGESTION_PLAN_REPORT_PATH,
    auto_rebuild_kg_after_approval: bool = True,
    raw_root: Path | str | None = None,
    kg_build_root: Path | str | None = None,
    processed_4b_dir: Path | str | None = None,
) -> dict[str, Any]:
    normalized_decision = normalize_action(decision)
    decision_map = {"approve": "approved", "reject": "rejected", "needs_revision": "needs_revision"}
    if normalized_decision not in decision_map:
        raise StaticRefreshError("decision must be approve/同意 or reject/拒绝")

    queue_summary = update_review_queue_decision(
        review_queue_path=review_queue_path,
        candidate_id=candidate_id,
        decision=decision_map[normalized_decision],
        reviewer=reviewer,
        review_notes=review_notes,
    )
    updated_items = load_review_queue(review_queue_path)
    updated_item = find_review_item(updated_items, candidate_id)

    processed_write: dict[str, Any] = {}
    ingestion_plan_summary: dict[str, Any] = {}
    automatic_kg_rebuild: dict[str, Any] = {
        "status": "not_requested",
        "processed_assets_modified": False,
    }
    if normalized_decision == "approve":
        processed_write = write_approved_processed_item(
            updated_item,
            approved_items_path=approved_items_path,
            manifest_path=approved_manifest_path,
        )
        ingestion_plan_summary = generate_approved_ingestion_plan(
            review_queue_path=review_queue_path,
            plan_path=ingestion_plan_path,
            report_path=ingestion_plan_report_path,
            persist=True,
        )
        if auto_rebuild_kg_after_approval:
            from fire_agent_demo.control_planes.resource_refresh.static_asset_builder import (
                process_approved_static_assets,
            )

            build_kwargs: dict[str, Any] = {
                "approved_items_path": approved_items_path,
                "approved_only": True,
                "fallback_to_all_when_no_approved": False,
                "promote_to_processed": True,
                "confirm_promote": True,
                "rebuild_kg": True,
                "approval_context": {
                    "approved": True,
                    "candidate_id": candidate_id,
                    "reviewer": reviewer,
                    "review_notes": review_notes,
                    "decision": decision_map[normalized_decision],
                    "reviewed_at": (
                        updated_item.get("human_review", {}).get("reviewed_at")
                        if isinstance(updated_item.get("human_review"), dict)
                        else None
                    ),
                },
            }
            if raw_root is not None:
                build_kwargs["raw_root"] = raw_root
            if kg_build_root is not None:
                build_kwargs["build_root"] = kg_build_root
            if processed_4b_dir is not None:
                build_kwargs["processed_4b_dir"] = processed_4b_dir
            try:
                automatic_kg_rebuild = process_approved_static_assets(
                    **build_kwargs
                )
                automatic_kg_rebuild["status"] = "completed"
            except Exception as exc:
                automatic_kg_rebuild = {
                    "status": "failed",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "processed_assets_modified": False,
                }

    result = {
        "stage": "static_refresh_human_decision_v1",
        "action": normalized_decision,
        "candidate_id": candidate_id,
        "reviewer": reviewer,
        "decision": decision_map[normalized_decision],
        "review_queue_path": str(review_queue_path),
        "review_queue_summary": queue_summary,
        "updated_item": review_item_preview(updated_item),
        "processed_write": processed_write,
        "ingestion_plan_summary": ingestion_plan_summary,
        "automatic_kg_rebuild": automatic_kg_rebuild,
        "audit_log_path": str(audit_log_path),
        "safety_boundary": {
            "approved_candidate_enters_processed_manifest": normalized_decision == "approve",
            "rejected_candidate_enters_audit_only": normalized_decision == "reject",
            "actual_4b_evidence_rebuild_performed": bool(
                automatic_kg_rebuild.get("safety_boundary", {}).get(
                    "actual_4b_evidence_chunks_written"
                )
            ),
            "actual_kg_triple_rebuild_performed": bool(
                automatic_kg_rebuild.get("safety_boundary", {}).get(
                    "actual_kg_triples_rebuilt"
                )
            ),
            "actual_4a_rebuild_performed": False,
            "actual_graphrag_rebuild_performed": False,
        },
    }
    audit_status = (
        "completed_with_rebuild_error"
        if automatic_kg_rebuild.get("status") == "failed"
        else "completed"
    )
    append_audit_event(action=normalized_decision, status=audit_status, summary=result, audit_log_path=audit_log_path)
    return result
