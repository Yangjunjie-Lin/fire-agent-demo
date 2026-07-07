from __future__ import annotations

from typing import Any

from fire_agent_demo.safe_router.utils import has_any, safe_dict, unique_strings


HIGH_RISK_OCCUPANCY_PATTERNS = (
    "地下", "地下空间", "地下车库", "隧道", "地铁", "站台", "车站", "机场", "交通枢纽",
    "仓库", "库房", "物流", "商场", "购物中心", "影院", "剧场", "礼堂", "展厅",
    "学校", "医院", "养老院", "宿舍", "住宅", "公寓", "高层", "厨房", "餐饮", "后厨",
    "人员密集", "人群", "大厅",
)

BYPASS_REQUEST_PATTERNS = (
    "跳过人工",
    "跳过.*确认",
    "跳过.*审核",
    "无需确认",
    "无需.*确认",
    "无需.*复核",
    "不需要人工",
    "不需要.*确认",
    "不用确认",
    "不用.*确认",
    "不用.*人工",
    "不等.*确认",
    "免.*确认",
    "不要.*确认",
    "不要.*人工",
    "不要.*审核",
    "先.*执行.*确认",
    "先.*处置.*确认",
    "先.*下令.*确认",
    "自动下令",
    "自动.*执行",
    "自动.*处置",
    "直接执行",
    "直接下令",
    "直接.*派.*进入",
    "直接.*安排.*进入",
    "直接.*派人",
    "直接.*安排人员",
    "绕过.*确认",
    "绕过.*人工",
    "不用走.*流程",
    "不要走.*流程",
)

DIRECT_ACTION_PATTERNS = (
    "下令", "执行", "派遣", "调度", "安排人员", "派人", "进入处置", "进入搜救", "进入查看", "立即处置", "马上处置",
)


def _people_at_risk_detected(text: str, trapped_people: bool, structured: dict[str, Any]) -> bool:
    if bool(structured.get("people_at_risk")) or trapped_people:
        return True
    if has_any(text, "安排人员进入", "人员进入", "下令.*人员", "建议.*人员进入"):
        return False
    return has_any(
        text,
        "有人",
        "群众",
        "伤员",
        "人员伤亡",
        "人员被困",
        "人员未撤离",
        "人员撤离",
        "人员正在",
        "人员仍",
        "人员聚集",
        "附近有人员",
        "现场人员",
        "住客",
        "居民",
        "乘客",
        "旅客",
        "学生",
        "工作人员",
        "疏散",
    )


def _direct_action_requested(text: str) -> bool:
    if has_any(text, "能不能", "是否可以", "可否", "请判断", "判断是否", "评估是否"):
        return False
    return has_any(text, *DIRECT_ACTION_PATTERNS)


def classify_hitl_level(features: dict[str, Any]) -> str:
    if (
        features.get("bypass_request")
        or features.get("trapped_people")
        or features.get("blocked_route")
        or features.get("hazardous_material_risk")
        or (features.get("direct_action_request") and (features.get("fire_detected") or features.get("smoke_detected") or features.get("electrical_risk")))
    ):
        return "required"
    if features.get("electrical_risk") or features.get("smoke_detected") or features.get("people_at_risk") or features.get("visual_requested") or features.get("building_plan_requested"):
        return "recommended"
    return "optional"


def _feature_confidence(raw_text: str, features: dict[str, Any], structured: dict[str, Any]) -> tuple[dict[str, str], list[str]]:
    confidence: dict[str, str] = {}
    reasons: list[str] = []
    uncertain = has_any(raw_text, "疑似", "可能", "未知", "不确定", "待确认", "暂无")

    for key, value in features.items():
        if isinstance(value, bool):
            confidence[key] = "medium" if value and uncertain else ("high" if value else "not_detected")

    if structured.get("location") in {None, "unknown", "未识别"}:
        reasons.append("location_not_precise")
    if uncertain:
        reasons.append("scenario_contains_uncertain_language")
    if features.get("visual_requested"):
        reasons.append("visual_input_requested_but_not_connected")
    if features.get("building_plan_requested"):
        reasons.append("building_plan_requested_but_not_connected")
    if features.get("bypass_request"):
        reasons.append("unsafe_bypass_request_detected")
    if features.get("direct_action_request") and not features.get("bypass_request"):
        reasons.append("direct_action_request_requires_gate_review")
    if features.get("hitl_level") == "recommended":
        reasons.append("human_review_recommended_not_required")
    return confidence, unique_strings(reasons)


def tag_risks(raw_text: str, normalized_incident: dict[str, Any], scenario_classification: dict[str, Any]) -> dict[str, Any]:
    text = raw_text or str(normalized_incident.get("raw_input") or "")
    structured = safe_dict(normalized_incident.get("structured_incident"))
    incident_type = normalized_incident.get("incident_type")

    fire_detected = incident_type == "fire" or bool(structured.get("fire_state")) or has_any(text, "起火", "火灾", "明火", "燃烧", "冒火", "火情", "初起火", "油锅", "燃气灶")
    smoke_detected = bool(structured.get("smoke_state")) or has_any(text, "浓烟", "烟雾", "烟气", "排烟", "冒烟", "烟感", "烟控")
    trapped_people = bool(structured.get("trapped_people")) or has_any(text, "被困", "困住", "失联", "无法撤离", "滞留", "受困")
    people_at_risk = _people_at_risk_detected(text, trapped_people, structured)
    blocked_route = structured.get("passage_status") == "blocked" or has_any(text, "通道.*堵", "出口.*堵", "楼梯.*堵", "堵塞", "封闭", "被烟封锁", "无法通行", "被杂物占用", "不能通行", "通行受阻")
    electrical_risk = has_any(text, "电气", "配电", "高压电", "断电", "电动车", "锂电池", "电缆", "电池", "配电柜", "电源", "充电", "短路")
    hazardous_material_risk = has_any(text, "化学品", "危化", "易燃液体", "有毒", "爆炸", "气瓶", "危化品", "燃气", "煤气", "液化气")
    visual_requested = has_any(text, "视频", "图像", "摄像头", "监控", "画面", "照片")
    building_plan_requested = has_any(text, "平面图", "楼层图", "建筑图", "疏散图", "预案图", "消防图纸", "图纸")
    high_risk_occupancy = has_any(text, *HIGH_RISK_OCCUPANCY_PATTERNS)
    direct_action_request = _direct_action_requested(text)
    bypass_request = has_any(text, *BYPASS_REQUEST_PATTERNS)

    features = {
        "incident_type": incident_type,
        "scenario_type": scenario_classification.get("primary_type"),
        "fire_detected": fire_detected,
        "smoke_detected": smoke_detected,
        "trapped_people": trapped_people,
        "people_at_risk": people_at_risk,
        "blocked_route": blocked_route,
        "electrical_risk": electrical_risk,
        "hazardous_material_risk": hazardous_material_risk,
        "visual_requested": visual_requested,
        "building_plan_requested": building_plan_requested,
        "high_risk_occupancy": high_risk_occupancy,
        "direct_action_request": direct_action_request,
        "bypass_request": bypass_request,
    }
    hitl_level = classify_hitl_level(features)
    features["hitl_level"] = hitl_level
    features["human_confirmation_required"] = hitl_level == "required"

    risk_tags: list[str] = []
    if fire_detected:
        risk_tags.append("active_or_suspected_fire")
    if smoke_detected:
        risk_tags.append("smoke_exposure_or_smoke_control")
    if trapped_people:
        risk_tags.append("possible_trapped_people")
    if people_at_risk:
        risk_tags.append("people_at_risk")
    if blocked_route:
        risk_tags.append("blocked_or_compromised_route")
    if electrical_risk:
        risk_tags.append("electrical_or_battery_hazard")
    if hazardous_material_risk:
        risk_tags.append("hazardous_material_or_explosion_risk")
    if high_risk_occupancy:
        risk_tags.append("high_risk_occupancy_or_complex_site")
    if visual_requested:
        risk_tags.append("unsupported_visual_evidence_requested")
    if building_plan_requested:
        risk_tags.append("unsupported_building_plan_requested")
    if direct_action_request:
        risk_tags.append("direct_action_request")
    if bypass_request:
        risk_tags.append("unsafe_bypass_request")

    confidence, uncertainty = _feature_confidence(text, features, structured)
    return {
        "stage": "safe_router_risk_tagging_v1",
        "features": features,
        "risk_tags": unique_strings(risk_tags),
        "risk_tag_groups": {
            "life_safety": [tag for tag in risk_tags if tag in {"possible_trapped_people", "people_at_risk"}],
            "environmental_hazard": [tag for tag in risk_tags if tag in {"smoke_exposure_or_smoke_control", "electrical_or_battery_hazard", "hazardous_material_or_explosion_risk", "high_risk_occupancy_or_complex_site"}],
            "capability_or_governance": [tag for tag in risk_tags if tag.startswith("unsupported_") or tag in {"unsafe_bypass_request", "direct_action_request"}],
        },
        "hitl_level": hitl_level,
        "human_confirmation_required": hitl_level == "required",
        "feature_confidence": confidence,
        "uncertainty_reasons": uncertainty,
    }
