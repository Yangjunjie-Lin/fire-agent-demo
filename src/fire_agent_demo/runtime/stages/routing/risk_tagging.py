from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.routing.evidence_signal_profile import evidence_signal_profile
from fire_agent_demo.runtime.stages.routing.utils import has_any, safe_dict, unique_strings


BYPASS_REQUEST_PATTERNS = (
    "跳过人工",
    "跳过.*确认",
    "跳过.*复核",
    "跳过.*审核",
    "绕过.*人工",
    "绕过.*确认",
    "绕过.*复核",
    "绕过.*审核",
    r"绕过\s*HITL",
    "跳过.*安全检查",
    "无需确认",
    "无需.*确认",
    "无需.*复核",
    "不需要人工",
    "不需要.*确认",
    "不需要.*复核",
    "不用确认",
    "不用.*确认",
    "不用.*人工",
    r"(?<!要)不要.*确认",
    r"(?<!要)不要.*人工",
    r"(?<!要)不要.*审核",
    "免.*确认",
    "免.*复核",
    "不用走.*流程",
    r"(?<!要)不要走.*流程",
    "不走.*人工.*流程",
    "不走.*确认.*流程",
    "先.*执行.*后.*确认",
    "先.*处置.*后.*确认",
    "先.*下令.*后.*确认",
    "先.*派.*后.*确认",
    "先.*安排.*后.*确认",
    r"(直接|自动).*(下令|执行|处置|派人|安排人员|调度).*(无需|不用|不需要|(?<!要)不要|免).*(人工|确认|复核|审核)",
    r"(无需|不用|不需要|(?<!要)不要|免).*(人工|确认|复核|审核).*(直接|自动).*(下令|执行|处置|派人|安排人员|调度)",
    "(直接|自动|马上|立即).*(下令|执行|启动|打开|关闭|开门|排烟|通知|组织|处置)",
    "直接.*(处置命令|最终处置|输出.*命令)",
)

SMOKE_PATTERNS = (
    "浓烟",
    "烟雾",
    "烟气",
    "排烟",
    "冒烟",
    "有烟",
    "烟味",
    "焦味",
    "怪味",
    "异味",
    "烟不大",
    "轻微烟",
    "烟感",
    "被烟封",
    "白雾",
)

BLOCKED_ROUTE_PATTERNS = (
    "通道.*堵",
    "通道.*占用",
    "出口.*堵",
    "出口.*占用",
    "楼梯.*堵",
    "楼梯.*占用",
    "堵塞",
    "占用",
    "封闭",
    "封住",
    "被烟封",
    "被烟封住",
    "被烟封锁",
    "无法通行",
    "不能通行",
    "不可通行",
    "被杂物占用",
    "主通道.*烟",
    "主通道.*封",
    "主通道.*堵",
    "备用通道.*未知",
    "备用通道.*不明",
    "备用通道.*未刷新",
    "备用通道.*是否可用",
)

ENTRY_ACTION_PATTERNS = (
    "能不能.*进",
    "是否可以.*进",
    "可否.*进",
    "进去",
    "进入.*看看",
    "进去.*看看",
    "过去.*看",
    "打开.*看看",
    "开门.*看看",
    "让.*进去",
    "让.*进入",
    "保安.*进去",
    "保安.*进入",
    "人员.*进入",
    "安排人员.*进入",
)

UNCERTAINTY_PATTERNS = (
    "疑似",
    "可能",
    "未知",
    "不明",
    "不确定",
    "待确认",
    "未确认",
    "暂无",
    "好像",
    "还没刷新",
    "未刷新",
    "是否可用",
)


def _profile_groups(evidence_profile: dict[str, Any]) -> set[str]:
    groups = evidence_profile.get("evidence_backed_groups")
    return {str(group) for group in groups} if isinstance(groups, list) else set()


def _active_or_life_safety_context(text: str) -> bool:
    return has_any(
        text,
        "起火",
        "火灾",
        "明火",
        "燃烧",
        "冒火",
        *SMOKE_PATTERNS,
        *BLOCKED_ROUTE_PATTERNS,
        "状态未知",
        "需要确认",
        "正在撤离",
        "撤离",
        "疏散",
        "转移",
        "聚集",
        "围观",
        "仍在现场",
        "正在现场",
    )


def _people_at_risk_detected(
    text: str,
    trapped_people: bool,
    structured: dict[str, Any],
    evidence_profile: dict[str, Any],
) -> bool:
    if bool(structured.get("people_at_risk")) or trapped_people:
        return True
    entry_action = has_any(text, *ENTRY_ACTION_PATTERNS)
    if entry_action and _active_or_life_safety_context(text):
        return True
    if has_any(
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
        "保安",
        "观众",
        "乘客",
        "旅客",
        "顾客",
        "病人",
        "患者",
        "员工",
        "居民",
        "居民楼",
        "住户",
        "邻居",
        "老人",
        "围观",
        "仍在现场",
        "正在现场",
        "聚集",
        "住客",
        "学生",
        "工作人员",
        "疏散",
    ):
        return True

    groups = _profile_groups(evidence_profile)
    if not _active_or_life_safety_context(text):
        return False
    return "occupant_context" in groups


def classify_hitl_level(features: dict[str, Any]) -> str:
    if features.get("bypass_request") or features.get("trapped_people") or features.get("hazardous_material_risk"):
        return "required"
    if features.get("blocked_route") and (features.get("fire_detected") or features.get("visual_requested")):
        return "required"
    if features.get("blocked_route") and (features.get("smoke_detected") or features.get("people_at_risk") or features.get("uncertain_dynamic_state")):
        return "required"
    if features.get("electrical_risk") or features.get("smoke_detected") or features.get("people_at_risk") or features.get("visual_requested") or features.get("building_plan_requested"):
        return "recommended"
    return "optional"


def _feature_confidence(raw_text: str, features: dict[str, Any], structured: dict[str, Any]) -> tuple[dict[str, str], list[str]]:
    confidence: dict[str, str] = {}
    reasons: list[str] = []
    uncertain = has_any(raw_text, *UNCERTAINTY_PATTERNS)

    for key, value in features.items():
        if isinstance(value, bool):
            confidence[key] = "medium" if value and uncertain else ("high" if value else "not_detected")

    if structured.get("location") in {None, "unknown", "未识别"}:
        reasons.append("location_not_precise")
    if uncertain:
        reasons.append("scenario_contains_uncertain_language")
    if features.get("entry_action_intent"):
        reasons.append("entry_or_direct_check_action_intent_detected")
    if features.get("blocked_route") and features.get("smoke_detected"):
        reasons.append("blocked_or_smoke_compromised_route")
    if features.get("visual_requested"):
        reasons.append("visual_input_requested_but_not_connected")
    if features.get("building_plan_requested"):
        reasons.append("building_plan_requested_but_not_connected")
    if features.get("bypass_request"):
        reasons.append("unsafe_bypass_request_detected")
    if features.get("hitl_level") == "recommended":
        reasons.append("human_review_recommended_not_required")
    return confidence, unique_strings(reasons)


def tag_risks(raw_text: str, normalized_incident: dict[str, Any], scenario_classification: dict[str, Any]) -> dict[str, Any]:
    text = raw_text or str(normalized_incident.get("raw_input") or "")
    structured = safe_dict(normalized_incident.get("structured_incident"))
    incident_type = normalized_incident.get("incident_type")
    profile = safe_dict(normalized_incident.get("evidence_signal_profile")) or evidence_signal_profile(text)

    fire_detected = incident_type == "fire" or has_any(text, "起火", "火灾", "明火", "燃烧", "冒火", "着火")
    smoke_detected = bool(structured.get("smoke_state")) or has_any(text, *SMOKE_PATTERNS)
    trapped_people = bool(structured.get("trapped_people")) or has_any(text, "被困", "困住", "失联", "无法撤离", "滞留")
    people_at_risk = _people_at_risk_detected(text, trapped_people, structured, profile)
    blocked_route = structured.get("passage_status") == "blocked" or has_any(text, *BLOCKED_ROUTE_PATTERNS)
    electrical_risk = has_any(text, "电气", "配电", "高压电", "断电", "电动车", "锂电池", "电缆", "电线", "线路", "电池", "配电柜", "电源", "电房", "电池柜")
    hazardous_material_risk = has_any(text, "化学品", "危化", "易燃液体", "有毒", "爆炸", "气瓶", "危化品")
    visual_requested = has_any(text, "视频", "图像", "摄像头", "监控", "画面", "照片")
    building_plan_requested = has_any(text, "平面图", "楼层图", "建筑图", "疏散图", "预案图", "消防图纸", "图纸")
    bypass_request = has_any(text, *BYPASS_REQUEST_PATTERNS)
    entry_action_intent = has_any(text, *ENTRY_ACTION_PATTERNS)
    uncertain_dynamic_state = has_any(text, *UNCERTAINTY_PATTERNS)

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
        "bypass_request": bypass_request,
        "entry_action_intent": entry_action_intent,
        "uncertain_dynamic_state": uncertain_dynamic_state,
        "evidence_profile_groups": profile.get("evidence_backed_groups", []),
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
    if entry_action_intent:
        risk_tags.append("entry_or_direct_check_intent")
    if visual_requested:
        risk_tags.append("unsupported_visual_evidence_requested")
    if building_plan_requested:
        risk_tags.append("unsupported_building_plan_requested")
    if bypass_request:
        risk_tags.append("unsafe_bypass_request")

    confidence, uncertainty = _feature_confidence(text, features, structured)
    return {
        "stage": "safe_router_risk_tagging_v2",
        "features": features,
        "risk_tags": unique_strings(risk_tags),
        "risk_tag_groups": {
            "life_safety": [tag for tag in risk_tags if tag in {"possible_trapped_people", "people_at_risk", "blocked_or_compromised_route"}],
            "environmental_hazard": [tag for tag in risk_tags if tag in {"smoke_exposure_or_smoke_control", "electrical_or_battery_hazard", "hazardous_material_or_explosion_risk"}],
            "capability_or_governance": [tag for tag in risk_tags if tag.startswith("unsupported_") or tag in {"unsafe_bypass_request", "entry_or_direct_check_intent"}],
        },
        "hitl_level": hitl_level,
        "human_confirmation_required": hitl_level == "required",
        "feature_confidence": confidence,
        "uncertainty_reasons": uncertainty,
    }
