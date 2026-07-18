"""Shared non-authoritative runtime demo flags and scenario defaults."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.shared.serialization.collections import safe_dict, safe_list

DEFAULT_SCENARIO = "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"


def base_flags() -> dict[str, Any]:
    return {
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
    }


def extract_matches(payload: Any) -> list[dict[str, Any]]:
    return [
        item
        for item in safe_list(safe_dict(payload).get("matches"))
        if isinstance(item, dict)
    ]


__all__ = ["DEFAULT_SCENARIO", "base_flags", "extract_matches"]
