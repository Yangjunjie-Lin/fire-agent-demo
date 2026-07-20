"""Bounded deterministic incident query decomposition."""

from __future__ import annotations

from typing import Any

QUERY_TYPES = (
    "applicable_rules",
    "hazard_mechanism",
    "evacuation_route",
    "trapped_people",
    "equipment_state",
    "suppression_constraints",
    "historical_case",
    "missing_dynamic_state",
    "contradiction_check",
)

TRIGGERS = {
    "applicable_rules": ("rule", "regulation", "规范", "法规", "应急"),
    "hazard_mechanism": ("fire", "smoke", "hazard", "火", "烟", "爆炸", "电气"),
    "evacuation_route": ("route", "exit", "evacuation", "通道", "出口", "疏散"),
    "trapped_people": ("trapped", "occupancy", "被困", "人员", "伤亡"),
    "equipment_state": ("equipment", "sprinkler", "hydrant", "设备", "喷淋", "消火栓"),
    "suppression_constraints": ("suppress", "water", "灭火", "断电", "用水"),
    "historical_case": ("case", "accident", "事故", "案例"),
    "missing_dynamic_state": ("unknown", "missing", "未知", "缺失", "确认"),
    "contradiction_check": ("conflict", "contradict", "冲突", "矛盾"),
}


def decompose_query(incident: dict[str, Any], *, max_subqueries: int = 9) -> dict[str, Any]:
    raw = " ".join(
        str(incident.get(key) or "")
        for key in ("raw_text", "normalized_text", "scenario", "description")
    ).lower()
    subqueries: list[dict[str, Any]] = []
    for query_type in QUERY_TYPES:
        triggers = [term for term in TRIGGERS[query_type] if term.lower() in raw]
        if triggers or query_type in {"applicable_rules", "contradiction_check"}:
            subqueries.append(
                {
                    "query_id": f"QUERY_{len(subqueries) + 1:02d}",
                    "query_type": query_type,
                    "text": " ".join(
                        dict.fromkeys(
                            [query_type.replace("_", " ")] + triggers + ([raw] if raw else [])
                        )
                    ),
                    "trigger_terms": triggers,
                    "required": query_type in {"applicable_rules", "contradiction_check"},
                }
            )
        if len(subqueries) >= max(1, min(max_subqueries, len(QUERY_TYPES))):
            break
    return {
        "schema_version": "controlled-query-decomposition-v1",
        "subqueries": subqueries,
        "bounded": True,
        "max_subqueries": max_subqueries,
    }
