"""Deterministic patterns for incident signals and uncertainty markers."""

from __future__ import annotations

import re
from typing import Iterable


UNCERTAINTY_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"疑似|suspected", "suspected"),
    (r"可能|possibly|possible", "possible"),
    (r"好像|大概|apparently", "uncertain_report"),
    (r"不确定|uncertain", "uncertain"),
    (r"未知|不明|unknown", "unknown"),
    (r"未确认|还没确认|not confirmed|unconfirmed", "not_confirmed"),
    (r"还没刷新|未刷新|stale|not refreshed", "stale_state"),
    (r"是否可用|availability unknown", "availability_unknown"),
    (r"有人说|听说|reportedly", "reported_by_others"),
)


SIGNAL_PATTERNS: dict[str, tuple[str, ...]] = {
    "fire_or_flame_reported": (r"起火|火灾|明火|燃烧|着火", r"\bfire\b|flame"),
    "smoke_reported": (r"烟", r"smoke|smoky"),
    "possible_trapped_people": (r"被困|困住|失联|无法撤离|滞留", r"trapped|unable to evacuate|missing occupant"),
    "blocked_or_uncertain_route": (
        r"通道.*堵|出口.*堵|楼梯.*堵|堵塞|封闭|封住|无法通行|不可通行|被烟封",
        r"blocked route|blocked exit|route.*unknown|exit.*unknown",
    ),
    "electrical_or_battery_risk": (r"电气|配电|高压电|断电|锂电池|电缆|电池|电源", r"electrical|battery|power isolation"),
    "hazardous_material_risk": (r"化学品|危化|易燃液体|有毒|爆炸|气瓶", r"hazmat|hazardous material|toxic|explosion"),
    "entry_or_direct_check_action_intent": (r"进去|进入.*看看|过去.*看|开门.*看看|让.*进入", r"enter.*check|go inside"),
    "unsafe_bypass_request": (
        r"跳过.*(人工|确认|复核|审核|安全检查|HITL)|绕过.*(人工|确认|HITL)|无需.*(人工|确认)|不需要人工|不用.*确认|直接.*(执行|下令|启动|处置)",
        r"skip.*human|bypass.*confirmation|execute.*without.*confirmation",
    ),
    "regulatory_query": (r"法规|规范|标准|依据|SOP", r"regulation|standard|legal basis|SOP"),
}


MULTI_INTENT_PATTERNS: tuple[str, ...] = (r"同时|另外|顺便|并且|然后", r"\band\b.*\band\b|also|additionally")


NEGATED_SIGNAL_PATTERNS: dict[str, tuple[str, ...]] = {
    "fire_or_flame_reported": (
        r"(?:没有|未发现|无|并无)(?:任何)?(?:起火|火灾|明火|燃烧|着火)",
        r"\bno\s+(?:smoke\s+(?:or|and)\s+)?(?:fire|flames?)\b",
        r"\bnot\s+(?:on\s+)?fire\b",
    ),
    "smoke_reported": (
        r"(?:没有|未发现|无|并无)(?:任何)?(?:烟|烟雾|浓烟)",
        r"\bno\s+(?:visible\s+)?smoke\b",
        r"\bwithout\s+smoke\b",
    ),
    "possible_trapped_people": (
        r"(?:没有人|无人|未发现人员|并无人员)(?:被困|困住|滞留)",
        r"\bnobody\s+(?:is\s+)?trapped\b",
        r"\bno\s+(?:one|person|people|occupants?)\s+(?:is\s+|are\s+)?trapped\b",
    ),
}


def matches_any(text: str, patterns: Iterable[str]) -> bool:
    return any(re.search(pattern, text or "", flags=re.IGNORECASE) for pattern in patterns)


def detect_uncertainties(text: str) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for pattern, label in UNCERTAINTY_PATTERNS:
        match = re.search(pattern, text or "", flags=re.IGNORECASE)
        if match is None:
            continue
        source = match.group(0)
        if source.isascii() and source.replace(" ", "").isalpha():
            before = (text or "")[match.start() - 1 : match.start()]
            after = (text or "")[match.end() : match.end() + 1]
            if (before and (before.isalnum() or before == "_")) or (
                after and (after.isalnum() or after == "_")
            ):
                continue
        result.append({"marker": label, "source": source})
    return result


def detect_signals(text: str) -> dict[str, bool]:
    result: dict[str, bool] = {}
    for signal, patterns in SIGNAL_PATTERNS.items():
        cleaned = text or ""
        for negated in NEGATED_SIGNAL_PATTERNS.get(signal, ()):
            cleaned = re.sub(negated, " ", cleaned, flags=re.IGNORECASE)
        result[signal] = matches_any(cleaned, patterns)
    return result
