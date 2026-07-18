"""Read-only resource-foundation and refresh control-plane projections."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.control_planes.resource_admin.adapters.offline_knowledge_adapter import (
    build_offline_knowledge_dry_run,
)
from fire_agent_demo.shared.paths import REPO_ROOT


def _base_flags() -> dict[str, Any]:
    return {
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
    }


def _module_result(
    *,
    module_id: str,
    status: str,
    input_summary: dict[str, Any],
    output_summary: dict[str, Any],
    errors: list[str] | None = None,
    ready_for_integration: bool = False,
) -> dict[str, Any]:
    return {
        "stage": "module_run_result_v1",
        "module_id": module_id,
        "status": status,
        "input_summary": input_summary,
        "output_summary": output_summary,
        "errors": errors or [],
        "ready_for_integration": ready_for_integration,
        **_base_flags(),
    }


def build_offline_knowledge_foundation_result() -> dict[str, Any]:
    """Return the legacy read-only foundation readiness projection."""

    summary = build_offline_knowledge_dry_run(REPO_ROOT)
    source_registry = summary.get("source_registry_preview")
    source_categories = (
        source_registry.get("source_categories", [])
        if isinstance(source_registry, dict)
        else []
    )
    asset_readiness = summary.get("asset_readiness_summary")
    return _module_result(
        module_id="offline_knowledge_foundation",
        status="completed",
        input_summary={"repo_root": str(REPO_ROOT), "read_only": True},
        output_summary={
            "source_category_count": len(source_categories),
            "asset_group_count": len(asset_readiness)
            if isinstance(asset_readiness, dict)
            else 0,
            "automatic_ingestion_performed": False,
            "processed_assets_modified": False,
        },
        ready_for_integration=True,
    )


def build_static_knowledge_refresh_result(
    mode: str = "controlled_run",
) -> dict[str, Any]:
    """Describe a refresh request without performing a protected write."""

    foundation = build_offline_knowledge_foundation_result()
    output = dict(foundation["output_summary"])
    output.update({"mode": mode, "stable_processed_assets_overwritten": False})
    return _module_result(
        module_id="static_knowledge_refresh",
        status="completed" if mode != "confirmed_write" else "requires_confirmation",
        input_summary={"mode": mode},
        output_summary=output,
        errors=(
            []
            if mode != "confirmed_write"
            else ["confirmed_write is not performed by this run script"]
        ),
        ready_for_integration=mode != "confirmed_write",
    )


__all__ = [
    "build_offline_knowledge_foundation_result",
    "build_static_knowledge_refresh_result",
]
