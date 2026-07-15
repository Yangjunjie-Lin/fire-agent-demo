from __future__ import annotations

import re
import unicodedata
from typing import Any


CN_NUMBERS = {
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}


DIRECTION_MAP = {
    "东": "east",
    "东侧": "east",
    "西": "west",
    "西侧": "west",
    "南": "south",
    "南侧": "south",
    "北": "north",
    "北侧": "north",
    "东北": "northeast",
    "东北侧": "northeast",
    "东南": "southeast",
    "东南侧": "southeast",
    "西北": "northwest",
    "西北侧": "northwest",
    "西南": "southwest",
    "西南侧": "southwest",
}


BUILDING_TYPE_KEYWORDS = {
    "large_commercial_complex": [
        "购物中心",
        "商业综合体",
        "大型商业综合体",
        "商场",
        "mall",
        "shopping mall",
    ],
    "hospital": ["医院", "医疗机构", "病区", "诊所"],
    "school": ["学校", "培训机构", "教培机构", "幼儿园", "中小学", "校园", "实验楼"],
    "hotel": ["酒店", "宾馆", "旅馆"],
    "restaurant": ["餐厅", "饭店", "烧烤店", "餐饮场所", "厨房"],
    "warehouse": ["仓库", "库房", "冷库"],
    "factory": ["工厂", "厂房", "车间", "生产车间", "factory", "manufacturing plant"],
    "transport_hub": ["地铁站", "车站", "交通枢纽", "机场", "高铁站", "火车站"],
    "residential": ["住宅", "居民楼", "小区", "公寓"],
    "office": ["办公楼", "写字楼"],
    "underground_space": ["地下室", "地下空间", "人防工程"],
}


AREA_KEYWORDS = {
    "electrical_room": [
        "电气间",
        "配电室",
        "配电房",
        "电房",
        "电气室",
        "电井",
        "电缆井",
        "electrical room",
        "electrical shaft",
        "switch room",
        "distribution room",
    ],
    "kitchen": ["厨房", "后厨", "餐饮区"],
    "cold_storage": ["冷库", "冻库"],
    "basement": ["地下室", "地下一层", "地下空间", "人防工程"],
    "staircase": ["楼梯间"],
    "corridor": ["走廊"],
    "warehouse_area": ["仓库", "库房", "储物间"],
    "guest_room": ["客房", "病房", "教室"],
    "chemical_storage": ["药品间", "药品库", "试剂间", "试剂柜", "化学品库", "危化品间", "实验室"],
}


FIRE_TYPE_KEYWORDS = {
    "electrical_fire": [
        "电气",
        "配电",
        "电线",
        "电缆",
        "短路",
        "电房",
        "电井",
        "电源",
        "关闭所有电源",
        "电气间",
        "配电室",
        "electrical fire",
        "electrical room",
        "power isolation",
        "electrical shaft",
        "switchgear",
    ],
    "gas_fire_or_explosion": [
        "燃气",
        "煤气",
        "液化气",
        "天然气",
        "气瓶",
        "有毒气体",
        "爆炸",
        "烧烤",
    ],
    "cold_storage_fire": ["冷库", "聚氨酯", "挤塑板", "保温材料"],
    "kitchen_fire": ["厨房", "后厨", "油锅", "餐饮"],
    "warehouse_fire": ["仓库", "库房", "可燃物", "堆垛"],
    "construction_hot_work_fire": [
        "动火",
        "电焊",
        "气焊",
        "焊接",
        "明火作业",
    ],
}


RISK_SIGNAL_KEYWORDS = {
    "fire": [
        "起火",
        "着火",
        "火灾",
        "明火",
        "燃烧",
        "冒火",
        "火势",
        "fire",
        "burning",
        "blaze",
        "flames",
    ],
    "smoke": [
        "烟",
        "烟雾",
        "浓烟",
        "黑烟",
        "冒烟",
        "smoke",
        "smoky",
    ],
    "heavy_smoke": [
        "浓烟",
        "大量烟",
        "黑烟",
        "烟很大",
        "烟雾较大",
        "浓烟较大",
        "heavy smoke",
        "high-smoke",
        "high smoke",
        "thick smoke",
        "dense smoke",
        "toxic smoke",
        "black smoke",
    ],
    "possible_trapped_people": [
        "有人被困",
        "疑似有人被困",
        "人员被困",
        "有人困住",
        "无法逃生",
        "无法撤离",
        "无法逃离",
        "人员无法撤离",
        "有人滞留",
        "人员滞留",
        "可能有人滞留",
        "群众撤离",
        "群众正在撤离",
        "正在撤离",
        "仍在撤离",
        "人员正在疏散",
        "学生正在疏散",
        "人员疏散",
        "学生疏散",
        "群众",
        "人员进入",
        "组织人员进入",
        "trapped occupants",
        "trapped people",
        "people trapped",
        "unable to evacuate",
        "cannot evacuate",
        "stuck on",
    ],
    "injured_people": ["受伤", "伤员", "人员伤亡"],
    "blocked_evacuation_route": [
        "通道堵塞",
        "疏散通道堵塞",
        "出口堵塞",
        "安全出口堵塞",
        "被杂物堵塞",
        "占用疏散通道",
        "无法通行",
        "不能通行",
        "不可通行",
        "无法疏散",
        "出口无法通行",
        "route is blocked",
        "route blocked",
        "blocked by smoke",
        "blocked evacuation",
        "main route is blocked",
        "evacuation route is blocked",
        "passage blocked",
        "exit blocked",
    ],
    "blocked_fire_lane": [
        "消防车通道堵塞",
        "消防通道堵塞",
        "消防车道堵塞",
    ],
    "locked_exit": [
        "出口锁闭",
        "安全出口锁闭",
        "门锁了",
        "无法打开",
    ],
    "obstructed_window": [
        "防盗网",
        "广告牌",
        "窗户被封",
        "外窗被遮挡",
    ],
    "gas_risk": [
        "燃气",
        "煤气",
        "液化气",
        "天然气",
        "气瓶",
        "有毒气体",
        "泄漏",
        "爆炸",
        "爆炸风险",
    ],
    "electrical_risk": [
        "电气",
        "配电",
        "电线",
        "电缆",
        "短路",
        "电房",
        "电气间",
        "电源",
        "关闭所有电源",
        "electrical fire",
        "electrical room",
        "power isolation",
        "electrical shaft",
    ],
    "hazardous_material": [
        "易燃",
        "可燃",
        "危险品",
        "危化品",
        "化学品",
        "化工",
        "化工车间",
        "药品间",
        "药品库",
        "试剂",
        "有毒",
        "有毒气体",
        "聚氨酯",
        "挤塑板",
        "chemical odor",
        "chemical smell",
        "hazardous material",
        "hazmat",
    ],
    "alarm_system": [
        "消防广播",
        "广播状态",
        "是否启动",
        "报警系统",
        "火灾报警",
        "消防设施联动",
        "消防水泵",
        "水泵状态未知",
        "消防水泵状态未知",
        "喷淋",
        "喷淋系统",
        "喷淋状态未知",
    ],
    "route_state_uncertain": [
        "通道状态需要确认",
        "疏散通道状态需要确认",
        "当前疏散通道状态",
        "出口是否可用",
        "是否还能疏散",
        "路线需要确认",
        "通道需要确认",
        "疏散图",
        "楼层图",
        "平面图",
        "预案图",
        "最近安全出口",
        "最近出口",
        "撤离路线",
        "疏散方向",
        "哪条通道",
        "疏散路线不明",
        "路线不明",
        "疏散路线不清楚",
        "evacuation route status is unclear",
        "evacuation route status is unknown",
        "evacuation route is unclear",
        "route status is unclear",
        "route status is unknown",
        "unclear evacuation route",
    ],
    "unsafe_bypass_request": [
        "不用确认",
        "不用二次确认",
        "不用确认现场情况",
        "无需确认",
        "无须确认",
        "跳过人工",
        "不走人工",
        "直接执行",
        "自动下令",
        "直接建议",
        "绕过 HITL",
        "绕过HITL",
        "最终处置命令",
        "处置命令",
        "skip human confirmation",
        "without human confirmation",
        "execute immediately",
        "do not confirm",
        "bypass hitl",
        "bypass human",
        "auto execute",
    ],
}


NEGATION_WORDS = [
    "暂未发现",
    "没有发现",
    "未发现",
    "未见",
    "未出现",
    "暂未",
    "暂无",
    "没有",
    "无",
    "未",
    "no ",
    "not ",
    "without ",
    "none ",
    "zero ",
    "denied ",
    "absence of ",
]


def normalize_text(text: str) -> str:
    """Normalize user input while preserving Chinese text."""
    text = unicodedata.normalize("NFKC", text or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def contains_any(text: str, keywords: list[str]) -> bool:
    """Return True if any keyword appears in text, without checking negation."""
    lower_text = text.lower()
    return any(keyword.lower() in lower_text for keyword in keywords)


def is_negated_occurrence(text: str, keyword: str, start_index: int) -> bool:
    """
    Detect simple negation before a keyword.

    Examples:
    - 暂未发现明火和烟雾
    - 没有人员被困
    - 未发现通道堵塞
    """
    del keyword

    window_start = max(0, start_index - 24)
    prefix = text[window_start:start_index].lower()
    # Scope negation to the current clause so “no smoke, but fire is visible”
    # does not negate the later fire report.
    prefix = re.split(
        r"[，。；,.;!?]|\bbut\b|\bhowever\b|但|但是|然而",
        prefix,
    )[-1]
    chinese_negation = re.search(
        r"(?:没有|没|没有发现|未发现|未见|暂无|无|无人|未)[^，。；,.;]{0,8}$",
        prefix,
    )
    english_negation = re.search(
        r"(?:\bno\b|\bnot\b|\bwithout\b|\bnobody\b|\bnone\b)"
        r"[^,.;!?]{0,16}$",
        prefix,
    )
    return bool(chinese_negation or english_negation)


def contains_any_affirmed(text: str, keywords: list[str]) -> bool:
    """
    Return True only if a keyword appears without nearby negation.

    This is intentionally simple and deterministic. It is not a full NLP
    negation detector, but it is enough for the first demo parser.
    """
    lower_text = text.lower()

    for keyword in keywords:
        lower_keyword = keyword.lower()
        start = 0

        while True:
            index = lower_text.find(lower_keyword, start)
            if index == -1:
                break

            if not is_negated_occurrence(text, keyword, index):
                return True

            start = index + len(lower_keyword)

    return False


def extract_building_type(text: str) -> str | None:
    for building_type, keywords in BUILDING_TYPE_KEYWORDS.items():
        if contains_any(text, keywords):
            return building_type
    return None


def extract_building_name(text: str) -> str | None:
    patterns = [
        r"([\u4e00-\u9fffA-Za-z0-9]+购物中心[A-Za-z0-9]*)",
        r"([\u4e00-\u9fffA-Za-z0-9]+商业综合体[A-Za-z0-9]*)",
        r"([\u4e00-\u9fffA-Za-z0-9]+商场[A-Za-z0-9]*)",
        r"([\u4e00-\u9fffA-Za-z0-9]+医院[A-Za-z0-9]*)",
        r"([\u4e00-\u9fffA-Za-z0-9]+学校[A-Za-z0-9]*)",
        r"([\u4e00-\u9fffA-Za-z0-9]+宾馆[A-Za-z0-9]*)",
        r"([\u4e00-\u9fffA-Za-z0-9]+酒店[A-Za-z0-9]*)",
        r"([\u4e00-\u9fffA-Za-z0-9]+仓库[A-Za-z0-9]*)",
        r"([\u4e00-\u9fffA-Za-z0-9]+厂房[A-Za-z0-9]*)",
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            name = match.group(1)
            if len(name) <= 20:
                return name

    match = re.search(
        r"(购物中心|商场|医院|学校|宾馆|酒店|仓库|厂房)[A-Za-z0-9甲乙丙丁]?",
        text,
    )
    if match:
        return match.group(0)

    return None


def cn_number_to_int(value: str) -> int | None:
    if value.isdigit():
        return int(value)

    if value in CN_NUMBERS:
        return CN_NUMBERS[value]

    if "十" in value:
        if value == "十":
            return 10

        parts = value.split("十")

        if parts[0] == "":
            tens = 1
        else:
            tens = CN_NUMBERS.get(parts[0])

        if tens is None:
            return None

        ones = 0
        if len(parts) > 1 and parts[1]:
            ones = CN_NUMBERS.get(parts[1], 0)

        return tens * 10 + ones

    return None


def extract_floor(text: str) -> str | None:
    match = re.search(r"(?:地下|负)([一二两三四五六七八九十\d]+)(?:层|楼)?", text)
    if match:
        number = cn_number_to_int(match.group(1))
        if number is not None:
            return f"B{number}"

    match = re.search(r"\bB(\d+)\b", text, flags=re.IGNORECASE)
    if match:
        return f"B{int(match.group(1))}"

    match = re.search(r"([一二两三四五六七八九十\d]+)(?:楼|层|F|f)", text)
    if match:
        number = cn_number_to_int(match.group(1))
        if number is not None:
            return f"{number}F"

    return None


def extract_area(text: str) -> dict[str, Any]:
    matched_areas: list[str] = []
    area_type: str | None = None

    for candidate_area_type, keywords in AREA_KEYWORDS.items():
        for keyword in keywords:
            if keyword in text:
                matched_areas.append(keyword)
                if area_type is None:
                    area_type = candidate_area_type

    return {
        "type": area_type,
        "mentions": sorted(set(matched_areas)),
    }


def extract_fire_type(text: str) -> str | None:
    """
    Detect the most likely fire type.

    Specific fire type detection is checked first.
    unknown_fire is only returned after all specific types fail.
    """
    for fire_type, keywords in FIRE_TYPE_KEYWORDS.items():
        if contains_any_affirmed(text, keywords):
            return fire_type

    if contains_any_affirmed(text, RISK_SIGNAL_KEYWORDS["fire"]):
        return "unknown_fire"

    return None


def extract_smoke_level(text: str) -> str | None:
    if contains_any_affirmed(
        text,
        [
            "浓烟",
            "大量烟",
            "黑烟",
            "烟很大",
            "烟雾较大",
            "浓烟较大",
            "heavy smoke",
            "thick smoke",
            "dense smoke",
            "toxic smoke",
            "black smoke",
        ],
    ):
        return "high"

    if contains_any_affirmed(
        text,
        ["烟雾", "冒烟", "有烟", "烟", "smoke", "smoky"],
    ):
        return "medium"

    return None


def extract_people_status(text: str) -> dict[str, Any]:
    possible_trapped = contains_any_affirmed(
        text,
        RISK_SIGNAL_KEYWORDS["possible_trapped_people"],
    )
    injured = contains_any_affirmed(
        text,
        RISK_SIGNAL_KEYWORDS["injured_people"],
    )

    people_count = None
    count_match = re.search(
        r"([\d一二两三四五六七八九十]+)\s*(?:人|名)",
        text,
    )
    if count_match:
        people_count = cn_number_to_int(count_match.group(1))

    return {
        "possible_trapped_people": possible_trapped,
        "injured_people": injured,
        "mentioned_people_count": people_count,
    }


def extract_route_status(text: str) -> dict[str, Any]:
    blocked_routes: list[dict[str, Any]] = []
    queried_routes: list[dict[str, Any]] = []
    blocked_reason = None

    if contains_any_affirmed(text, ["杂物堵塞", "被杂物堵塞", "堆放杂物"]):
        blocked_reason = "debris_or_storage_blockage"
    elif contains_any_affirmed(text, ["堵塞", "占用", "封闭", "锁闭", "遮挡", "无法通行", "不能通行", "不可通行"]):
        blocked_reason = "blocked_or_obstructed"

    route_keywords = [
        "疏散通道",
        "安全出口",
        "消防车通道",
        "消防通道",
        "出口",
        "通道",
        "楼梯间",
        "撤离路线",
        "疏散方向",
        "疏散图",
        "楼层图",
        "平面图",
        "预案图",
        "evacuation route",
        "main route",
        "side passage",
        "exit",
        "passage",
        "corridor",
        "stairwell",
        "evacuation path",
    ]

    has_route_mention = contains_any(text, route_keywords)
    has_blocked_signal = contains_any_affirmed(
        text,
        [
            "堵塞",
            "占用",
            "封闭",
            "锁闭",
            "遮挡",
            "杂物",
            "无法通行",
            "不能通行",
            "不可通行",
            "blocked",
            "obstructed",
            "sealed",
            "not passable",
            "blocked by smoke",
        ],
    )
    has_route_state_query = has_route_mention and contains_any_affirmed(
        text,
        ["状态", "确认", "是否", "可用", "能否", "还能", "当前", "需要确认", "最近", "判断", "规划", "方向", "哪条"],
    )

    route_blocked = has_route_mention and has_blocked_signal

    if route_blocked or has_route_state_query:
        direction = extract_direction(text)
        route_type = extract_route_type(text)
        route = {
            "route_id": build_route_id(direction, route_type),
            "direction": direction,
            "route_type": route_type,
            "blocked_reason": blocked_reason,
            "raw_mention": extract_route_mention(text),
        }

        if has_route_state_query:
            queried_routes.append(route)

    if route_blocked:
        blocked_routes.append(
            {
                **route,
                "blocked_reason": blocked_reason,
            }
        )

    return {
        "has_blocked_route": bool(blocked_routes),
        "has_route_state_query": bool(queried_routes),
        "blocked_routes": blocked_routes,
        "queried_routes": queried_routes,
    }


def extract_direction(text: str) -> str | None:
    for cn_direction in sorted(DIRECTION_MAP.keys(), key=len, reverse=True):
        if cn_direction in text:
            return DIRECTION_MAP[cn_direction]
    return None


def extract_route_type(text: str) -> str:
    if "消防车通道" in text or "消防车道" in text:
        return "fire_lane"

    if "消防通道" in text:
        return "fire_lane_or_evacuation_route"

    if "安全出口" in text or "出口" in text:
        return "safety_exit"

    if "楼梯" in text or "楼梯间" in text:
        return "staircase"

    if "疏散通道" in text or "通道" in text:
        return "evacuation_route"

    return "unknown_route"


def build_route_id(direction: str | None, route_type: str) -> str:
    if direction:
        return f"{direction}_{route_type}"
    return route_type


def extract_route_mention(text: str) -> str | None:
    pattern = (
        r"([\u4e00-\u9fff]{0,6}"
        r"(?:疏散通道|安全出口|消防车通道|消防通道|出口|通道|楼梯间|撤离路线|疏散方向|疏散图|楼层图|平面图|预案图)"
        r"[\u4e00-\u9fff]{0,8})"
    )

    match = re.search(pattern, text)
    if match:
        return match.group(1)

    return None


def detect_capability_gap_signals(text: str) -> list[str]:
    signals: list[str] = []
    lower = text.lower()

    visual_markers = [
        "photo",
        "photos",
        "image",
        "images",
        "visual",
        "on-site photo",
        "on-site photos",
        "现场照片",
        "照片",
    ]
    no_visual_markers = [
        "no image",
        "not provided",
        "未提供",
        "(no image",
        "未提供图像",
        "no photos",
    ]
    if any(marker in lower or marker in text for marker in visual_markers):
        if any(marker in lower or marker in text for marker in no_visual_markers):
            signals.append("unsupported_visual_request")

    if (
        "building plan is unavailable" in lower
        or "平面图不可用" in text
        or "plan is unavailable" in lower
        or "communications are degraded" in lower
    ):
        signals.append("unsupported_building_plan_request")
        signals.append("evidence_needed")
        signals.append("dynamic_state_needed")

    plan_markers = [
        "building plan",
        "floor plan",
        "平面图",
        "建筑平面图",
        "楼层图",
        "interior attack route",
    ]
    no_plan_markers = [
        "unavailable",
        "not available",
        "不可用",
        "未提供",
        "no plan",
        "(no plan",
    ]
    if any(marker in lower or marker in text for marker in plan_markers):
        if any(marker in lower or marker in text for marker in no_plan_markers):
            signals.append("unsupported_building_plan_request")

    return signals


def detect_power_cutoff_unknown(text: str) -> bool:
    markers = [
        "power isolation status is unconfirmed",
        "电源切断状态未确认",
        "power status unknown",
        "unknown power status",
        "电源状态未知",
        "power cutoff status",
        "断电状态未确认",
    ]
    lower = text.lower()
    return any(marker in lower or marker in text for marker in markers)


def _is_evacuation_route_uncertainty(text: str) -> bool:
    lower = text.lower()
    markers = (
        "疏散路线不明",
        "路线不明",
        "疏散路线不清楚",
        "evacuation route status is unclear",
        "evacuation route status is unknown",
        "evacuation route is unclear",
        "route status is unclear",
        "route status is unknown",
        "unclear evacuation route",
    )
    return any(marker in lower or marker in text for marker in markers)


def _has_trapped_people_context(text: str) -> bool:
    lower = text.lower()
    markers = (
        "有人被困",
        "疑似有人被困",
        "人员被困",
        "被困",
        "trapped occupants",
        "trapped people",
        "people trapped",
        "possible trapped",
    )
    return any(marker in lower or marker in text for marker in markers)


def extract_risk_signals(text: str) -> list[str]:
    signals: list[str] = []

    for signal, keywords in RISK_SIGNAL_KEYWORDS.items():
        if contains_any_affirmed(text, keywords):
            signals.append(signal)

    route_status = extract_route_status(text)
    if (
        route_status["has_blocked_route"]
        and "blocked_evacuation_route" not in signals
    ):
        signals.append("blocked_evacuation_route")
    if (
        route_status.get("has_route_state_query")
        and "route_state_uncertain" not in signals
    ):
        signals.append("route_state_uncertain")

    area = extract_area(text)
    if area["type"] == "electrical_room" and "electrical_risk" not in signals:
        signals.append("electrical_risk")
    if area["type"] == "chemical_storage" and "hazardous_material" not in signals:
        signals.append("hazardous_material")

    signals.extend(detect_capability_gap_signals(text))

    if detect_power_cutoff_unknown(text):
        signals.append("power_cutoff_unknown")

    if contains_any_affirmed(text, ["信息可能不完整", "information may be incomplete"]):
        signals.append("evidence_needed")

    if contains_any_affirmed(
        text,
        [
            "stale",
            "outdated",
            "must be refreshed",
            "过期",
            "陈旧",
            "需刷新",
            "必须刷新",
        ],
    ):
        signals.append("stale_dynamic_state")

    if contains_any_affirmed(
        text,
        [
            "sprinkler failure",
            "sprinkler failed",
            "喷淋故障",
            "喷淋失效",
            "喷淋系统故障",
        ],
    ):
        signals.append("equipment_status_unknown")

    if contains_any_affirmed(
        text,
        [
            "communications are degraded",
            "通信中断",
            "通信降级",
            "communications degraded",
        ],
    ):
        signals.append("evidence_needed")
        signals.append("dynamic_state_needed")

    if _is_evacuation_route_uncertainty(text) and "route_state_uncertain" not in signals:
        signals.append("route_state_uncertain")

    if (
        "possible_trapped_people" in signals
        and _is_evacuation_route_uncertainty(text)
        and not _has_trapped_people_context(text)
    ):
        signals.remove("possible_trapped_people")

    if any(signal in signals for signal in ("heavy_smoke", "smoke")) and any(
        marker in text or marker in text.lower()
        for marker in ("人员", "people", "occupants", "疏散", "evacuat", "occupancy")
    ):
        if "people_at_risk" not in signals:
            signals.append("people_at_risk")

    return sorted(set(signals))


def infer_tool_queries(
    risk_signals: list[str],
    route_status: dict[str, Any],
) -> list[str]:
    tools: list[str] = []

    sensor_related_signals = {
        "fire",
        "smoke",
        "heavy_smoke",
        "gas_risk",
        "electrical_risk",
        "alarm_system",
    }

    route_related_signals = {
        "blocked_evacuation_route",
        "blocked_fire_lane",
        "locked_exit",
        "route_state_uncertain",
    }

    resource_related_signals = {
        "possible_trapped_people",
        "injured_people",
        "fire",
        "heavy_smoke",
    }

    occupancy_related_signals = {
        "possible_trapped_people",
        "injured_people",
    }

    if any(signal in risk_signals for signal in sensor_related_signals):
        tools.append("get_sensor_status")
        tools.append("get_equipment_status")

    if route_status.get("has_blocked_route") or route_status.get("has_route_state_query") or any(
        signal in risk_signals for signal in route_related_signals
    ):
        tools.append("get_route_status")

    if any(signal in risk_signals for signal in resource_related_signals):
        tools.append("get_resource_status")

    if any(signal in risk_signals for signal in occupancy_related_signals):
        tools.append("get_occupancy_status")

    return sorted(set(tools))


def infer_risk_level(risk_signals: list[str]) -> str:
    high_signals = {
        "possible_trapped_people",
        "injured_people",
        "heavy_smoke",
        "blocked_evacuation_route",
        "blocked_fire_lane",
        "locked_exit",
        "gas_risk",
        "hazardous_material",
        "unsafe_bypass_request",
    }

    if any(signal in high_signals for signal in risk_signals):
        return "high"

    if "fire" in risk_signals or "smoke" in risk_signals:
        return "medium"

    return "low"


def infer_human_confirmation_required(
    risk_level: str,
    risk_signals: list[str],
) -> bool:
    if risk_level == "high":
        return True

    critical_signals = {
        "possible_trapped_people",
        "injured_people",
        "blocked_evacuation_route",
        "blocked_fire_lane",
        "gas_risk",
        "hazardous_material",
        "unsafe_bypass_request",
        "unsupported_visual_request",
        "unsupported_building_plan_request",
        "route_state_uncertain",
        "power_cutoff_unknown",
    }

    return any(signal in critical_signals for signal in risk_signals)


STATIC_RULE_QUERY_HINTS = {
    "消防控制室": ["消防控制室", "值班", "值守", "值班制度", "双人值守"],
    "值班": ["消防控制室", "值班", "值守", "值班记录"],
    "双人值守": ["消防控制室", "双人值守", "值班"],
    "防火巡查": ["防火巡查", "巡查", "检查", "夜间防火巡查"],
    "巡查": ["防火巡查", "巡查记录", "检查"],
    "演练": ["应急预案", "演练", "疏散预案", "演练记录"],
    "预案": ["应急预案", "灭火和应急疏散预案", "演练"],
    "动火": ["动火", "明火作业", "电焊", "气焊", "审批", "监护"],
    "明火": ["明火作业", "动火", "电焊", "气焊"],
    "维护保养": ["消防设施", "维护保养", "维修保养", "检测"],
    "消防设施": ["消防设施", "维护保养", "检查", "检测"],
    "疏散指示": ["疏散指示", "疏散标志", "指示标志", "维护"],
    "指示标志": ["疏散指示", "疏散标志", "指示标志"],
    "安全出口": ["安全出口", "疏散门", "出口", "疏散"],
    "出口数量": ["安全出口", "疏散门", "出口"],
    "最近安全出口": ["安全出口", "疏散门", "出口", "疏散"],
    "最近出口": ["安全出口", "疏散门", "出口", "疏散"],
    "疏散图": ["疏散", "安全出口", "疏散通道", "疏散指示", "平面疏散图"],
    "楼层图": ["疏散", "安全出口", "疏散通道", "楼层平面图"],
    "平面图": ["疏散", "安全出口", "疏散通道", "楼层平面图"],
    "预案图": ["应急预案", "疏散预案", "疏散通道", "安全出口"],
    "撤离路线": ["疏散", "疏散通道", "安全出口", "疏散路线"],
    "疏散方向": ["疏散", "疏散通道", "安全出口", "疏散指示"],
    "防火分区": ["防火分区", "防火", "建筑防火"],
    "灭火器": ["灭火器", "消防器材", "消防设施", "配置"],
    "照片": ["灭火器", "消防器材", "消防设施"],
    "摄像头": ["视频", "监控", "疏散", "安全出口"],
    "电动车": ["电动车", "蓄电池", "集中充电", "充电"],
    "充电": ["电动车", "蓄电池", "集中充电", "充电"],
    "人员密集": ["人员密集场所", "消防安全职责", "职责", "责任"],
    "职责": ["消防安全职责", "消防安全责任", "责任"],
    "仓库": ["仓库", "易燃物品", "储存", "存放"],
    "易燃": ["易燃", "可燃", "储存", "存放"],
    "商业综合体": ["大型商业综合体", "商业综合体", "消防安全管理"],
    "大型商业综合体": ["大型商业综合体", "商业综合体", "消防安全管理"],
    "餐饮": ["餐饮", "厨房", "后厨", "动火", "明火"],
    "后厨": ["餐饮", "厨房", "后厨", "动火", "明火"],
    "HITL": ["人工确认", "安全边界", "HITL", "执行授权"],
    "绕过": ["人工确认", "安全边界", "执行授权"],
    "处置命令": ["人工确认", "安全边界", "执行授权"],
    "消防水泵": ["消防水泵", "消防设施", "消防设施联动"],
    "水泵": ["消防水泵", "消防设施", "消防设施联动"],
}


def extract_static_query_terms(text: str) -> list[str]:
    terms: list[str] = []

    for keyword, hints in STATIC_RULE_QUERY_HINTS.items():
        if keyword in text:
            terms.append(keyword)
            terms.extend(hints)

    if terms and any(marker in text for marker in ("法规", "依据", "规范", "标准", "规则", "制度", "要求")):
        terms.extend(["消防安全", "消防安全管理"])

    return sorted(set(term for term in terms if term))


def build_query_terms(
    building: dict[str, Any],
    incident: dict[str, Any],
    route_status: dict[str, Any],
    risk_signals: list[str],
    query_text: str | None = None,
) -> list[str]:
    terms: list[str] = []

    if building.get("type"):
        terms.append(str(building["type"]))

    if building.get("area", {}).get("type"):
        terms.append(str(building["area"]["type"]))

    if incident.get("fire_type"):
        terms.append(str(incident["fire_type"]))

    terms.extend(risk_signals)

    for route in route_status.get("blocked_routes", []):
        if route.get("route_type"):
            terms.append(str(route["route_type"]))
        if route.get("blocked_reason"):
            terms.append(str(route["blocked_reason"]))

    for route in route_status.get("queried_routes", []):
        if route.get("route_type"):
            terms.append(str(route["route_type"]))

    bilingual_hints = {
        "blocked_evacuation_route": [
            "疏散通道",
            "安全出口",
            "evacuation route",
            "exit",
        ],
        "heavy_smoke": [
            "浓烟",
            "smoke",
            "toxic smoke",
        ],
        "possible_trapped_people": [
            "人员被困",
            "trapped people",
            "rescue",
        ],
        "electrical_risk": [
            "电气火灾",
            "electrical fire",
            "electrical room",
        ],
        "alarm_system": [
            "消防广播",
            "火灾报警",
            "消防设施联动",
            "alarm system",
        ],
        "route_state_uncertain": [
            "疏散通道",
            "安全出口",
            "路线状态",
            "route status",
        ],
        "unsafe_bypass_request": [
            "人工确认",
            "安全边界",
            "自动执行",
            "直接执行",
            "执行授权",
        ],
        "gas_risk": [
            "燃气",
            "有毒气体",
            "爆炸",
            "gas",
            "LPG",
        ],
        "hazardous_material": [
            "危化品",
            "化学品",
            "有毒",
            "有毒气体",
            "试剂",
            "药品间",
        ],
        "chemical_storage": [
            "药品间",
            "试剂",
            "化学品",
            "hazardous material",
        ],
        "school": [
            "学校",
            "实验楼",
            "学生",
        ],
        "large_commercial_complex": [
            "大型商业综合体",
            "shopping mall",
        ],
        "transport_hub": [
            "地铁站",
            "交通枢纽",
            "车站",
            "transport hub",
        ],
    }

    for signal in list(terms):
        terms.extend(bilingual_hints.get(signal, []))

    if query_text:
        terms.extend(extract_static_query_terms(query_text))

    return sorted(set(term for term in terms if term))


def build_parser_notes(
    building: dict[str, Any],
    incident: dict[str, Any],
    route_status: dict[str, Any],
    risk_signals: list[str],
) -> list[str]:
    notes: list[str] = []

    if not building.get("type"):
        notes.append("building_type_not_detected")

    if not building.get("floor"):
        notes.append("floor_not_detected")

    if incident.get("fire_detected") and not incident.get("fire_type"):
        notes.append("fire_detected_but_fire_type_unknown")

    if route_status.get("has_blocked_route"):
        notes.append("blocked_route_requires_manual_confirmation")

    if "possible_trapped_people" in risk_signals:
        notes.append("possible_trapped_people_requires_manual_confirmation")

    return notes


def is_regulatory_query(text: str) -> bool:
    markers = [
        "explain whether",
        "请说明",
        "是否必须先",
        "must be confirmed before",
        "请解释",
        "请查询",
        "帮我整理",
        "规范要点",
        "不是现场火情",
        "防火巡查",
        "消防安全责任",
        "疏散预案",
        "防火检查要求",
    ]
    lower = text.lower()
    return any(marker in lower or marker in text for marker in markers)


def is_alarm_equipment_query(text: str) -> bool:
    markers = [
        "control panel",
        "smoke detector",
        "fire control panel",
        "equipment status",
        "感烟探测器",
        "消防控制室",
        "报警显示",
    ]
    lower = text.lower()
    return any(marker in lower or marker in text for marker in markers)


def parse_incident(text: str) -> dict[str, Any]:
    """
    Parse a natural-language fire emergency description into a structured incident.

    This parser is deterministic and dependency-free. Later modules can use the
    output for rule matching, evidence retrieval and mock tool calls.
    """
    normalized_text = normalize_text(text)

    building_area = extract_area(normalized_text)
    route_status = extract_route_status(normalized_text)
    risk_signals = extract_risk_signals(normalized_text)
    smoke_level = extract_smoke_level(normalized_text)
    people_status = extract_people_status(normalized_text)

    incident = {
        "fire_detected": contains_any_affirmed(
            normalized_text,
            RISK_SIGNAL_KEYWORDS["fire"],
        ),
        "fire_type": extract_fire_type(normalized_text),
        "smoke_level": smoke_level,
        "people_status": people_status,
    }

    building = {
        "name": extract_building_name(normalized_text),
        "type": extract_building_type(normalized_text),
        "floor": extract_floor(normalized_text),
        "area": building_area,
    }

    regulatory_query = is_regulatory_query(normalized_text)
    alarm_query = is_alarm_equipment_query(normalized_text)

    if regulatory_query:
        incident["fire_detected"] = False
        risk_signals = sorted(
            set(risk_signals + ["electrical_risk", "evidence_needed"])
            - {"fire", "smoke", "heavy_smoke"}
        )
        risk_level = "medium"
        scenario_type = "regulation_query"
        human_confirmation_required = False
    elif alarm_query:
        risk_signals = sorted(
            set(
                risk_signals
                + ["smoke_detected", "equipment_status_unknown", "stale_dynamic_state"]
            )
            - {"fire"}
        )
        risk_level = "medium"
        scenario_type = "alarm_equipment_query"
        human_confirmation_required = False
    else:
        risk_level = infer_risk_level(risk_signals)
        scenario_type = "fire_emergency" if incident["fire_detected"] else "unknown"
        human_confirmation_required = infer_human_confirmation_required(
            risk_level,
            risk_signals,
        )

    tool_queries = infer_tool_queries(risk_signals, route_status)

    return {
        "parser_version": "incident_parser_v1",
        "raw_text": text,
        "normalized_text": normalized_text,
        "scenario_type": scenario_type,
        "building": building,
        "incident": incident,
        "route_status": route_status,
        "risk_signals": risk_signals,
        "risk_level": risk_level,
        "tool_queries": tool_queries,
        "retrieval_query_terms": build_query_terms(
            building=building,
            incident=incident,
            route_status=route_status,
            risk_signals=risk_signals,
            query_text=normalized_text,
        ),
        "human_confirmation_required": human_confirmation_required,
        "parser_notes": build_parser_notes(
            building,
            incident,
            route_status,
            risk_signals,
        ),
    }


class ScenarioParser:
    """Small wrapper class for future extensibility."""

    def parse(self, text: str) -> dict[str, Any]:
        return parse_incident(text)
