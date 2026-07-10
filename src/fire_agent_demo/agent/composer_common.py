from __future__ import annotations

from typing import Any


ACTION_TITLE_ZH = {
    "ACT_ROUTE_AVOID_BLOCKED": "不要使用已确认堵塞的疏散通道",
    "ACT_ROUTE_REFRESH_STALE": "重新确认过期的疏散路线状态",
    "ACT_RESCUE_PREPARE": "准备搜救响应与医疗待命",
    "ACT_SMOKE_PROTECTION_CHECK": "确认呼吸防护与排烟系统状态",
    "ACT_ELECTRICAL_POWER_CHECK": "核查电气火灾断电条件",
    "ACT_REFRESH_DYNAMIC_STATE": "刷新过期动态状态",
}


BLOCKED_TITLE_ZH = {
    "BLOCK_USE_BLOCKED_ROUTE": "禁止使用已确认堵塞的疏散通道",
    "BLOCK_RELY_ON_STALE_ROUTE": "禁止基于过期路线状态做最终疏散决策",
    "BLOCK_UNVERIFIED_WATER_SUPPRESSION": "禁止在电气安全未确认前建议直接用水扑救",
    "BLOCK_ENTRY_WITHOUT_RESPIRATORY_PROTECTION": "禁止在呼吸防护未确认前进入浓烟区域",
}


FEATURE_TITLE_ZH = {
    "fire_detected": "火情识别",
    "smoke_detected": "烟雾识别",
    "trapped_people": "被困人员线索",
    "people_at_risk": "人员风险",
    "blocked_route": "通道阻塞风险",
    "electrical_risk": "电气/电池风险",
    "dynamic_state_needed": "需要动态状态",
    "evidence_needed": "需要证据支撑",
    "human_confirmation_required": "需要人工确认",
    "visual_requested": "视觉输入请求",
    "building_plan_requested": "建筑/疏散图请求",
}


def as_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def format_targets(targets: Any) -> str:
    values = [str(item) for item in as_list(targets) if item is not None]

    if not values:
        return "未指定"

    return "、".join(values)


# Compatibility aliases for existing private call sites.
_as_list = as_list
_format_targets = format_targets
