from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.resource_refresh.review_queue import (
    DEFAULT_REVIEW_QUEUE_PATH,
    load_review_queue,
)
from fire_agent_demo.control_planes.resource_refresh.static_update import (
    DEFAULT_STATIC_UPDATE_DIR,
    write_json,
)


DEFAULT_INGESTION_PLAN_PATH = (
    DEFAULT_STATIC_UPDATE_DIR / "approved_ingestion_plan.json"
)
DEFAULT_INGESTION_PLAN_REPORT_PATH = (
    DEFAULT_STATIC_UPDATE_DIR / "approved_ingestion_plan.md"
)


FUTURE_INTERIM_ASSET_PATHS = [
    "data/interim/extracted_text/documents.jsonl",
    "data/interim/extracted_text/pages.jsonl",
    "data/interim/cleaned_chunks/chunks.jsonl",
    "data/interim/cleaned_documents/manifest.json",
]

FUTURE_DATABASE_ASSET_PATHS = [
    "data/processed/fire_agent.db",
]

FUTURE_STATIC_PROCESSED_ASSET_PATHS = [
    "data/processed/4A_cag_rules",
    "data/processed/4B_fire_kg_graphrag",
]

PROTECTED_NOT_UPDATED_ASSET_PATHS = [
    "data/processed/4C_dynamic_tools",
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def is_approved_for_ingestion(item: dict[str, Any]) -> bool:
    """Return True only when human review explicitly approved the item."""
    human_review = as_dict(item.get("human_review"))

    return (
        item.get("status") == "approved"
        and item.get("approved_for_ingestion") is True
        and human_review.get("decision") == "approved"
    )


def select_approved_review_items(
    review_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return [
        dict(item)
        for item in review_items
        if is_approved_for_ingestion(item)
    ]


def build_plan_item(
    review_item: dict[str, Any],
    *,
    ordinal: int,
) -> dict[str, Any]:
    human_review = as_dict(review_item.get("human_review"))
    ai_review = as_dict(review_item.get("ai_review"))

    return {
        "plan_item_id": f"PLAN_ITEM_{ordinal:04d}",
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
        "previous_clean_text_hash": review_item.get(
            "previous_clean_text_hash"
        ),
        "current_clean_text_hash": review_item.get("current_clean_text_hash"),
        "approval": {
            "approved_for_ingestion": True,
            "reviewer": human_review.get("reviewer"),
            "decision": human_review.get("decision"),
            "reviewed_at": human_review.get("reviewed_at"),
            "review_notes": human_review.get("review_notes"),
        },
        "ai_review_context": {
            "confidence_score": ai_review.get("confidence_score"),
            "confidence_level": ai_review.get("confidence_level"),
            "uncertainty_flags": ai_review.get("uncertainty_flags", []),
            "review_recommendation": ai_review.get("review_recommendation"),
        },
        "future_ingestion_preview": {
            "dry_run_only": True,
            "actual_ingestion_performed": False,
            "auto_ingestion_allowed": False,
            "requires_separate_manual_ingestion_step": True,
            "expected_existing_pipeline_reuse": [
                "foundation.data_pipeline.extract_corpus",
                "foundation.data_pipeline.chunk_pages",
                "foundation.database.replace_corpus",
                "foundation.kg_builder.build_candidate_kg",
                "scripts/pipeline/07_build_processed_data.py",
            ],
            "candidate_future_interim_assets": FUTURE_INTERIM_ASSET_PATHS,
            "candidate_future_database_assets": FUTURE_DATABASE_ASSET_PATHS,
            "candidate_future_static_processed_assets": (
                FUTURE_STATIC_PROCESSED_ASSET_PATHS
            ),
            "protected_not_updated_assets": PROTECTED_NOT_UPDATED_ASSET_PATHS,
        },
        "operator_notes": [
            "This is a dry-run plan item only.",
            "No Normative Rule / Knowledge-Evidence static processed assets are written by this step.",
            "Operational State Context dynamic tools are protected and not updated by static refresh.",
            "No SQLite database update is performed by this step.",
            "No KG or GraphRAG index update is performed by this step.",
            "Actual ingestion must be implemented as a separate manual step.",
        ],
    }


def summarize_plan_items(
    plan_items: list[dict[str, Any]],
) -> dict[str, Any]:
    categories = sorted(
        {
            str(item.get("category"))
            for item in plan_items
            if item.get("category")
        }
    )

    source_ids = [
        str(item.get("source_id"))
        for item in plan_items
        if item.get("source_id")
    ]

    return {
        "approved_plan_item_count": len(plan_items),
        "approved_source_count": len(set(source_ids)),
        "approved_source_ids": source_ids,
        "approved_categories": categories,
        "actual_ingestion_performed": False,
        "auto_ingestion_allowed": False,
        "processed_asset_update_allowed": False,
        "processed_asset_paths_touched": [],
        "future_static_processed_asset_paths": (
            FUTURE_STATIC_PROCESSED_ASSET_PATHS
        ),
        "protected_not_updated_asset_paths": PROTECTED_NOT_UPDATED_ASSET_PATHS,
        "database_update_allowed": False,
        "kg_update_allowed": False,
        "graphrag_index_update_allowed": False,
        "next_stage": "manual_ingestion_implementation_or_operator_review",
    }


def build_approved_ingestion_plan(
    review_items: list[dict[str, Any]],
    *,
    generated_at: str | None = None,
) -> dict[str, Any]:
    approved_items = select_approved_review_items(review_items)

    plan_items = [
        build_plan_item(item, ordinal=index)
        for index, item in enumerate(approved_items, start=1)
    ]

    return {
        "stage": "approved_static_update_ingestion_plan_v1",
        "mode": "dry_run_plan_preview",
        "generated_at": generated_at or utc_now_iso(),
        "input_review_item_count": len(review_items),
        "summary": summarize_plan_items(plan_items),
        "plan_items": plan_items,
        "notes": [
            "This plan is generated from human-approved static update review items.",
            "It previews future ingestion impact but does not perform ingestion.",
            "It does not write fire_agent.db.",
            "Future static ingestion may affect Normative Rule / Knowledge-Evidence static processed assets.",
            "Operational State Context dynamic tools are protected and not updated by static refresh.",
            "It does not rebuild KG or GraphRAG indexes.",
            "AI review cannot approve ingestion; only human-approved review items are included.",
        ],
    }


def build_markdown_ingestion_plan_report(
    plan: dict[str, Any],
) -> str:
    summary = as_dict(plan.get("summary"))
    plan_items = plan.get("plan_items", [])

    lines = [
        "# Approved Static Update Ingestion Plan Preview",
        "",
        "This report is a dry-run preview for human-approved static knowledge update candidates.",
        "",
        (
            "It does not perform ingestion, does not update `fire_agent.db`, "
            "and does not write Normative Rule Context / Knowledge-Evidence Context static processed assets. Operational State Context dynamic "
            "tools are protected and not updated by static refresh."
        ),
        "",
        "## Summary",
        "",
        f"- Stage: `{plan.get('stage')}`",
        f"- Mode: `{plan.get('mode')}`",
        f"- Generated at: `{plan.get('generated_at')}`",
        f"- Input review items: `{plan.get('input_review_item_count')}`",
        f"- Approved plan items: `{summary.get('approved_plan_item_count')}`",
        f"- Approved source count: `{summary.get('approved_source_count')}`",
        f"- Actual ingestion performed: `{summary.get('actual_ingestion_performed')}`",
        f"- Auto ingestion allowed: `{summary.get('auto_ingestion_allowed')}`",
        f"- Processed asset update allowed: `{summary.get('processed_asset_update_allowed')}`",
        "",
        "## Approved Sources",
        "",
    ]

    if not plan_items:
        lines.append("No human-approved update candidates are currently ready for ingestion planning.")
    else:
        lines.extend(
            [
                "| Plan item | Source ID | Category | Change status | Title |",
                "|---|---|---|---|---|",
            ]
        )

        for item in plan_items:
            lines.append(
                "| "
                + str(item.get("plan_item_id"))
                + " | "
                + str(item.get("source_id"))
                + " | "
                + str(item.get("category"))
                + " | "
                + str(item.get("change_status"))
                + " | "
                + str(item.get("title"))
                + " |"
            )

    lines.extend(
        [
            "",
            "## Future Impact Preview",
            "",
            (
                "If these items are later ingested by a separate manual "
                "ingestion step, the possible future updates are listed "
                "below. Protected assets are listed separately."
            ),
            "",
            "### Interim assets",
            "",
        ]
    )

    for path in FUTURE_INTERIM_ASSET_PATHS:
        lines.append(f"- `{path}`")

    lines.extend(
        [
            "",
            "### Database assets",
            "",
        ]
    )

    for path in FUTURE_DATABASE_ASSET_PATHS:
        lines.append(f"- `{path}`")

    lines.extend(
        [
            "",
            "### Future static processed assets",
            "",
        ]
    )

    for path in FUTURE_STATIC_PROCESSED_ASSET_PATHS:
        lines.append(f"- `{path}`")

    lines.extend(
        [
            "",
            "### Protected / not updated by static refresh",
            "",
        ]
    )

    for path in PROTECTED_NOT_UPDATED_ASSET_PATHS:
        lines.append(f"- `{path}`")

    lines.extend(
        [
            "",
            "## Safety Boundary",
            "",
            "- This step is dry-run only.",
            "- It does not call the KG builder.",
            "- It does not rebuild GraphRAG indexes.",
            "- It does not update CAG rules.",
            "- It does not write dynamic tools; Operational State Context assets remain protected.",
            "- It does not authorize automatic ingestion.",
            "- Actual ingestion requires a separate manual implementation and operator confirmation.",
            "",
        ]
    )

    return "\n".join(lines)


def write_ingestion_plan_files(
    plan: dict[str, Any],
    *,
    plan_path: Path | str = DEFAULT_INGESTION_PLAN_PATH,
    report_path: Path | str = DEFAULT_INGESTION_PLAN_REPORT_PATH,
) -> dict[str, str]:
    plan_path = Path(plan_path)
    report_path = Path(report_path)

    plan_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)

    write_json(plan_path, plan)

    report_path.write_text(
        build_markdown_ingestion_plan_report(plan),
        encoding="utf-8",
    )

    return {
        "plan_path": str(plan_path),
        "report_path": str(report_path),
    }


def generate_approved_ingestion_plan(
    *,
    review_queue_path: Path | str = DEFAULT_REVIEW_QUEUE_PATH,
    plan_path: Path | str = DEFAULT_INGESTION_PLAN_PATH,
    report_path: Path | str = DEFAULT_INGESTION_PLAN_REPORT_PATH,
    persist: bool = True,
) -> dict[str, Any]:
    review_items = load_review_queue(review_queue_path)
    plan = build_approved_ingestion_plan(review_items)

    written_files: dict[str, str] = {}

    if persist:
        written_files = write_ingestion_plan_files(
            plan,
            plan_path=plan_path,
            report_path=report_path,
        )

    return {
        "stage": "approved_static_update_ingestion_plan_generation_v1",
        "mode": "dry_run_plan_preview",
        "review_queue_path": str(review_queue_path),
        "plan_path": str(plan_path),
        "report_path": str(report_path),
        "written_files": written_files,
        "summary": plan["summary"],
        "auto_ingestion_allowed": False,
        "actual_ingestion_performed": False,
        "processed_asset_update_allowed": False,
        "next_stage": plan["summary"]["next_stage"],
    }
