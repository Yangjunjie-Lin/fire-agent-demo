from __future__ import annotations

import os
from pathlib import Path
from typing import Any


MAX_SAMPLE_FILES = 10
IGNORED_DIR_NAMES = {
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".git",
    ".venv",
    "venv",
}

ASSET_PATHS = (
    "data/raw",
    "data/raw/regulations",
    "data/raw/cases",
    "data/interim",
    "data/interim/extracted_text",
    "data/interim/cleaned_chunks",
    "data/interim/entity_candidates",
    "data/interim/relation_candidates",
    "data/interim/case_summaries",
    "data/processed",
    "data/processed/4A_cag_rules",
    "data/processed/4B_fire_kg_graphrag",
    "data/processed/4C_dynamic_tools",
)

SOURCE_CRAWLER_CANDIDATES = (
    "scrapers/fire_scraper/fire_scraper/spiders/mem_policy_spider.py",
    "scrapers/fire_scraper/fire_scraper/spiders/mem_accident_spider.py",
    "scrapers/fire_scraper/fire_scraper/spiders/scdf_spider.py",
    "scrapers/fire_scraper/fire_scraper/settings.py",
)

PIPELINE_ENTRYPOINT_CANDIDATES = (
    "scripts/pipeline/00_ocr_scanned_pdfs.py",
    "scripts/pipeline/01_extract_text.py",
    "scripts/pipeline/02_clean_chunks.py",
    "scripts/pipeline/03_build_database.py",
    "scripts/pipeline/04_build_candidate_kg.py",
    "scripts/pipeline/05_export_clean_text.py",
    "scripts/pipeline/06_validate_clean_corpus.py",
    "scripts/pipeline/07_build_processed_data.py",
    "scripts/pipeline/08_static_update_sampling.py",
    "scripts/pipeline/09_static_update_review_queue.py",
    "scripts/pipeline/10_static_update_ingestion_plan.py",
    "scripts/run_data_pipeline.py",
    "scripts/pipeline/run_data_pipeline.py",
    "src/fire_agent_demo/data_pipeline.py",
    "src/fire_agent_demo/foundation/data_pipeline.py",
    "src/fire_agent_demo/foundation/ingestion_plan.py",
)

SOURCE_CATEGORIES = (
    {
        "category_id": "regulations",
        "display_name": "Regulations and statutory guidance",
        "expected_raw_path": "data/raw/regulations",
        "refresh_mode": "dry_run_only",
        "automatic_ingestion_allowed": False,
        "human_review_required": True,
    },
    {
        "category_id": "accident_cases",
        "display_name": "Accident and case reports",
        "expected_raw_path": "data/raw/cases",
        "refresh_mode": "dry_run_only",
        "automatic_ingestion_allowed": False,
        "human_review_required": True,
    },
    {
        "category_id": "sop_guidance",
        "display_name": "SOP and operational guidance",
        "expected_raw_path": "data/raw/regulations",
        "refresh_mode": "dry_run_only",
        "automatic_ingestion_allowed": False,
        "human_review_required": True,
    },
)

PIPELINE_STAGES = (
    ("source_discovery", "dry_run_visible", False),
    ("raw_document_collection", "dry_run_visible", True),
    ("text_extraction", "dry_run_visible", True),
    ("text_cleaning", "dry_run_visible", True),
    ("chunking", "dry_run_visible", True),
    ("entity_candidate_extraction", "dry_run_visible", True),
    ("relation_candidate_extraction", "dry_run_visible", True),
    ("rule_asset_update", "deferred_write_stage", True),
    ("kg_evidence_update", "deferred_write_stage", True),
    ("dynamic_tool_seed_update", "deferred_write_stage", True),
    ("human_review_gate", "dry_run_visible", False),
)

REVIEW_GATES = (
    {
        "gate_id": "source_review_required",
        "required_before": "any_new_source_collection",
        "status": "not_requested",
        "automatic_approval_allowed": False,
    },
    {
        "gate_id": "processed_asset_write_review_required",
        "required_before": "any_data_processed_write",
        "status": "not_requested",
        "automatic_approval_allowed": False,
    },
    {
        "gate_id": "graph_rebuild_review_required",
        "required_before": "kg_or_graphrag_asset_rebuild",
        "status": "not_requested",
        "automatic_approval_allowed": False,
    },
)

DEFERRED_SCOPE = (
    "real_offline_refresh_execution",
    "crawler_or_scheduler_start",
    "external_network_download",
    "pdf_ocr_or_full_document_parsing",
    "text_extraction_execution",
    "chunk_generation",
    "entity_or_relation_extraction_execution",
    "source_registry_database_write",
    "ingestion_database_write",
    "processed_asset_write",
    "kg_or_graphrag_rebuild",
)


def safe_relative_path(repo_root: Path, path: Path) -> str:
    root = repo_root.resolve()
    resolved = path.resolve()
    try:
        return resolved.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def ensure_inside_repo(repo_root: Path, path: Path) -> bool:
    root = repo_root.resolve()
    try:
        path.resolve().relative_to(root)
    except ValueError:
        return False
    return True


def _iter_bounded_entries(repo_root: Path, root: Path) -> tuple[list[Path], list[str]]:
    entries: list[Path] = []
    warnings: list[str] = []
    for current_root, dir_names, file_names in os.walk(root, followlinks=False):
        current_path = Path(current_root)
        if not ensure_inside_repo(repo_root, current_path):
            warnings.append(f"Skipped directory outside repository: {current_path}")
            dir_names[:] = []
            continue

        kept_dirs: list[str] = []
        for name in dir_names:
            directory = current_path / name
            if name in IGNORED_DIR_NAMES:
                continue
            if directory.is_symlink() and not ensure_inside_repo(repo_root, directory):
                warnings.append(f"Skipped symlink outside repository: {safe_relative_path(repo_root, directory)}")
                continue
            kept_dirs.append(name)
        dir_names[:] = kept_dirs

        entries.extend(current_path / name for name in dir_names)
        entries.extend(current_path / name for name in file_names)
    return entries, warnings


def summarize_path(repo_root: Path, relative_path: str, *, max_sample_files: int = MAX_SAMPLE_FILES) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    target_path = (repo_root / relative_path).resolve()
    if not ensure_inside_repo(repo_root, target_path):
        return {
            "path": relative_path,
            "exists": False,
            "is_dir": False,
            "file_count": 0,
            "directory_count": 0,
            "sample_files": [],
            "warnings": [f"Path escapes repository root: {relative_path}"],
        }

    if not target_path.exists():
        return {
            "path": relative_path,
            "exists": False,
            "is_dir": False,
            "file_count": 0,
            "directory_count": 0,
            "sample_files": [],
            "warnings": [f"Path does not exist: {relative_path}"],
        }

    warnings: list[str] = []
    if target_path.is_symlink() and not ensure_inside_repo(repo_root, target_path):
        warnings.append(f"Skipped symlink outside repository: {relative_path}")
        return {
            "path": relative_path,
            "exists": True,
            "is_dir": target_path.is_dir(),
            "file_count": 0,
            "directory_count": 0,
            "sample_files": [],
            "warnings": warnings,
        }

    if target_path.is_file():
        return {
            "path": safe_relative_path(repo_root, target_path),
            "exists": True,
            "is_dir": False,
            "file_count": 1,
            "directory_count": 0,
            "sample_files": [safe_relative_path(repo_root, target_path)] if max_sample_files else [],
            "warnings": warnings,
        }

    if not target_path.is_dir():
        return {
            "path": safe_relative_path(repo_root, target_path),
            "exists": True,
            "is_dir": False,
            "file_count": 0,
            "directory_count": 0,
            "sample_files": [],
            "warnings": warnings,
        }

    entries, walk_warnings = _iter_bounded_entries(repo_root, target_path)
    warnings.extend(walk_warnings)
    file_count = 0
    directory_count = 0
    sample_files: list[str] = []
    for entry in entries:
        if entry.is_symlink() and not ensure_inside_repo(repo_root, entry):
            warnings.append(f"Skipped symlink outside repository: {safe_relative_path(repo_root, entry)}")
            continue
        if entry.is_dir():
            directory_count += 1
            continue
        if entry.is_file():
            file_count += 1
            if len(sample_files) < max_sample_files:
                sample_files.append(safe_relative_path(repo_root, entry))

    return {
        "path": safe_relative_path(repo_root, target_path),
        "exists": True,
        "is_dir": True,
        "file_count": file_count,
        "directory_count": directory_count,
        "sample_files": sample_files,
        "warnings": warnings,
    }


def _path_exists_preview(repo_root: Path, relative_paths: tuple[str, ...]) -> dict[str, dict[str, Any]]:
    return {relative_path: summarize_path(repo_root, relative_path, max_sample_files=0) for relative_path in relative_paths}


def _build_pipeline_stage_preview() -> dict[str, Any]:
    return {
        "preview_only": True,
        "pipeline_executed": False,
        "stages": [
            {
                "stage_id": stage_id,
                "status": status,
                "execution_allowed_in_phase_4": False,
                "writes_assets": writes_assets,
                "human_review_required": True,
            }
            for stage_id, status, writes_assets in PIPELINE_STAGES
        ],
    }


def _build_candidate_refresh_plan() -> list[dict[str, Any]]:
    return [
        {
            "candidate_id": "refresh_regulations_raw_preview",
            "source_category": "regulations",
            "target_asset_group": "data/raw/regulations",
            "mode": "dry_run_only",
            "execution_allowed_in_phase_4": False,
            "automatic_ingestion_allowed": False,
            "human_review_required": True,
            "expected_downstream_assets": [
                "data/interim/extracted_text",
                "data/interim/cleaned_chunks",
                "data/processed/4A_cag_rules",
                "data/processed/4B_fire_kg_graphrag",
            ],
        },
        {
            "candidate_id": "refresh_accident_cases_raw_preview",
            "source_category": "accident_cases",
            "target_asset_group": "data/raw/cases",
            "mode": "dry_run_only",
            "execution_allowed_in_phase_4": False,
            "automatic_ingestion_allowed": False,
            "human_review_required": True,
            "expected_downstream_assets": [
                "data/interim/extracted_text",
                "data/interim/case_summaries",
                "data/processed/4B_fire_kg_graphrag",
            ],
        },
        {
            "candidate_id": "refresh_dynamic_tool_seed_preview",
            "source_category": "sop_guidance",
            "target_asset_group": "data/processed/4C_dynamic_tools",
            "mode": "dry_run_only",
            "execution_allowed_in_phase_4": False,
            "automatic_ingestion_allowed": False,
            "human_review_required": True,
            "expected_downstream_assets": [
                "data/processed/4C_dynamic_tools",
            ],
        },
    ]


def build_offline_knowledge_dry_run(repo_root: Path) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    asset_readiness_summary = {
        relative_path: summarize_path(repo_root, relative_path)
        for relative_path in ASSET_PATHS
    }
    source_candidate_preview = _path_exists_preview(repo_root, SOURCE_CRAWLER_CANDIDATES)
    pipeline_entrypoint_preview = _path_exists_preview(repo_root, PIPELINE_ENTRYPOINT_CANDIDATES)
    warnings = [
        warning
        for summary in asset_readiness_summary.values()
        for warning in summary.get("warnings", [])
    ]

    return {
        "stage": "admin_offline_knowledge_dryrun_adapter_v1",
        "dry_run_only": True,
        "read_only": True,
        "research_demo_only": True,
        "demo_mode": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "crawler_started": False,
        "scheduler_started": False,
        "external_network_called": False,
        "refresh_executed": False,
        "text_extraction_executed": False,
        "chunking_executed": False,
        "entity_extraction_executed": False,
        "relation_extraction_executed": False,
        "kg_rebuild_executed": False,
        "graphrag_index_rebuild_executed": False,
        "automatic_ingestion_performed": False,
        "raw_assets_modified": False,
        "interim_assets_modified": False,
        "processed_assets_modified": False,
        "source_registry_preview": {
            "preview_only": True,
            "source_registry_created": False,
            "source_registry_written": False,
            "source_categories": [dict(category) for category in SOURCE_CATEGORIES],
            "source_candidate_preview": source_candidate_preview,
        },
        "pipeline_stage_preview": _build_pipeline_stage_preview(),
        "asset_readiness_summary": asset_readiness_summary,
        "pipeline_entrypoint_preview": pipeline_entrypoint_preview,
        "candidate_refresh_plan": _build_candidate_refresh_plan(),
        "review_gates": [dict(gate) for gate in REVIEW_GATES],
        "deferred_scope": list(DEFERRED_SCOPE),
        "warnings": warnings,
    }
