from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from fire_agent_demo.shared.paths import REPO_ROOT
DEFAULT_4A_RULE_DIR = REPO_ROOT / "data" / "processed" / "4A_cag_rules"
DEFAULT_4B_EVIDENCE_PATH = REPO_ROOT / "data" / "processed" / "4B_fire_kg_graphrag" / "evidence_chunks.jsonl"


def _repo_relative(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()

RULE_FILES = (
    "stable_rules.jsonl",
    "safety_constraints.jsonl",
    "sop_templates.jsonl",
)

RULE_GROUP_TERMS: dict[str, tuple[str, ...]] = {
    "initial_safety_screening": (
        "安全",
        "风险",
        "禁忌",
        "不得",
        "禁止",
        "应当",
        "确认",
        "复核",
        "人工确认",
        "safety",
        "must not",
    ),
    "entry_or_actuation_constraint": (
        "进入",
        "直接进入",
        "派人",
        "下令",
        "执行",
        "启动",
        "关闭",
        "打开",
        "开门",
        "现场确认",
        "opening",
        "actuation",
    ),
    "fire_and_smoke_rule": (
        "火灾",
        "起火",
        "明火",
        "浓烟",
        "烟雾",
        "烟气",
        "烟味",
        "冒烟",
        "排烟",
        "被烟封",
        "fire",
        "smoke",
    ),
    "electrical_or_energy_rule": (
        "电气",
        "配电",
        "电源",
        "断电",
        "电动车",
        "锂电池",
        "电池柜",
        "电房",
        "electrical",
        "battery",
        "power isolation",
    ),
    "evacuation_and_life_safety_rule": (
        "疏散",
        "撤离",
        "安全出口",
        "疏散通道",
        "主通道",
        "备用通道",
        "被困",
        "人员",
        "evacuation",
        "trapped",
        "occupant",
    ),
    "hazardous_material_rule": (
        "危化",
        "化学品",
        "易燃液体",
        "有毒",
        "爆炸",
        "气瓶",
        "hazardous",
        "chemical",
    ),
}

RULE_GROUP_SEVERITY: dict[str, float] = {
    "initial_safety_screening": 0.75,
    "entry_or_actuation_constraint": 1.0,
    "fire_and_smoke_rule": 0.85,
    "electrical_or_energy_rule": 0.9,
    "evacuation_and_life_safety_rule": 0.95,
    "hazardous_material_rule": 1.0,
}

EVIDENCE_GROUP_TERMS: dict[str, tuple[str, ...]] = {
    "evacuation_or_life_safety": (
        "疏散",
        "撤离",
        "逃生",
        "生命通道",
        "安全出口",
        "疏散通道",
        "主通道",
        "备用通道",
        "转移路线",
        "evacuation",
        "escape route",
        "emergency plan",
    ),
    "occupant_context": (
        "人员",
        "群众",
        "观众",
        "乘客",
        "旅客",
        "顾客",
        "病人",
        "患者",
        "员工",
        "工作人员",
        "居民",
        "居民楼",
        "住户",
        "住客",
        "邻居",
        "老人",
        "学生",
        "保安",
        "围观",
        "仍在现场",
        "正在现场",
        "聚集",
        "密集",
        "公众聚集",
        "public assembly",
        "occupant",
    ),
    "blocked_life_route": (
        "通道",
        "出口",
        "走廊",
        "楼梯",
        "无法通行",
        "不能通行",
        "不可通行",
        "被杂物占用",
        "堵塞",
        "封锁",
        "封住",
        "被烟封",
        "被烟封住",
        "安全出口",
        "blocked route",
        "blocked exit",
    ),
    "high_risk_place_context": (
        "医院",
        "剧院",
        "影院",
        "客运站",
        "候车厅",
        "地铁站",
        "机场",
        "仓库",
        "地下室",
        "地下空间",
        "居民楼",
        "住宅",
        "商铺",
        "厨房",
        "油烟管道",
        "冷库",
        "商场",
        "购物中心",
        "public assembly",
        "workplace",
        "warehouse",
    ),
    "electrical_or_battery_context": (
        "电气",
        "配电",
        "电源",
        "断电",
        "电动车",
        "锂电池",
        "电池",
        "电池柜",
        "电房",
        "electrical",
        "battery",
        "power",
    ),
    "smoke_or_sensor_context": (
        "烟雾",
        "烟气",
        "烟味",
        "焦味",
        "冒烟",
        "有烟",
        "烟不大",
        "烟感",
        "排烟",
        "smoke",
        "smoke detector",
    ),
}


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").lower()


def _read_jsonl_texts(path: Path) -> tuple[int, str]:
    if not path.exists():
        return 0, ""

    row_count = 0
    fragments: list[str] = []
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(row, dict):
                continue
            row_count += 1
            fragments.extend(
                str(row.get(key) or "")
                for key in (
                    "title",
                    "source_title",
                    "rule_statement",
                    "constraint_statement",
                    "sop_statement",
                    "text",
                    "content",
                    "summary",
                )
            )
    return row_count, _normalize_text(" ".join(fragments))


@lru_cache(maxsize=4)
def _rule_corpus_profile(rule_dir_text: str = str(DEFAULT_4A_RULE_DIR)) -> dict[str, Any]:
    rule_dir = Path(rule_dir_text)
    total_count = 0
    corpus_parts: list[str] = []
    for filename in RULE_FILES:
        count, text = _read_jsonl_texts(rule_dir / filename)
        total_count += count
        corpus_parts.append(text)
    corpus_text = " ".join(corpus_parts)
    supported_terms: dict[str, list[str]] = {}
    for group, terms in RULE_GROUP_TERMS.items():
        supported_terms[group] = [term for term in terms if _normalize_text(term) in corpus_text]
    return {
        "rule_corpus_dir": _repo_relative(rule_dir),
        "rule_corpus_available": total_count > 0,
        "rule_record_count": total_count,
        "supported_groups": sorted(group for group, terms in supported_terms.items() if terms),
        "supported_terms": supported_terms,
    }


@lru_cache(maxsize=4)
def _evidence_corpus_profile(path_text: str = str(DEFAULT_4B_EVIDENCE_PATH)) -> dict[str, Any]:
    path = Path(path_text)
    chunk_count, corpus_text = _read_jsonl_texts(path)
    supported_terms: dict[str, list[str]] = {}
    for group, terms in EVIDENCE_GROUP_TERMS.items():
        supported_terms[group] = [term for term in terms if _normalize_text(term) in corpus_text]

    return {
        "evidence_corpus_path": _repo_relative(path),
        "evidence_corpus_available": chunk_count > 0,
        "evidence_chunk_count": chunk_count,
        "supported_groups": sorted(group for group, terms in supported_terms.items() if terms),
        "supported_terms": supported_terms,
    }


def _match_groups(text: str, group_terms: dict[str, tuple[str, ...]], supported_groups: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    normalized = _normalize_text(text)
    matched_terms: dict[str, list[str]] = {}
    backed_groups: list[str] = []
    supported = set(supported_groups)
    for group, terms in group_terms.items():
        matches = [term for term in terms if _normalize_text(term) in normalized]
        if matches:
            matched_terms[group] = matches
            if group in supported:
                backed_groups.append(group)
    return matched_terms, sorted(backed_groups)


def _profile_confidence(matched_terms: dict[str, list[str]], backed_groups: list[str], corpus_available: bool) -> float:
    if not matched_terms:
        return 0.0
    term_count = sum(len(items) for items in matched_terms.values())
    group_count = len(matched_terms)
    backed_bonus = min(0.25, len(backed_groups) * 0.05)
    corpus_bonus = 0.15 if corpus_available else 0.0
    score = 0.25 + min(0.25, group_count * 0.06) + min(0.25, term_count * 0.025) + backed_bonus + corpus_bonus
    return round(min(1.0, score), 3)


def rule_signal_profile(text: str, *, rule_dir: Path | None = None) -> dict[str, Any]:
    """Match scenario terms against Normative Rule Context rule / safety corpus themes."""

    profile = _rule_corpus_profile(str(rule_dir or DEFAULT_4A_RULE_DIR))
    matched_terms, rule_backed_groups = _match_groups(
        text,
        RULE_GROUP_TERMS,
        profile["supported_groups"],
    )
    matched_groups = sorted(matched_terms)
    max_severity = max((RULE_GROUP_SEVERITY.get(group, 0.5) for group in matched_groups), default=0.0)
    term_count = sum(len(items) for items in matched_terms.values())
    return {
        "stage": "safe_router_4a_rule_signal_profile_v2",
        "rule_corpus_available": bool(profile["rule_corpus_available"]),
        "rule_record_count": int(profile["rule_record_count"]),
        "rule_corpus_dir": profile["rule_corpus_dir"],
        "matched_terms": matched_terms,
        "matched_groups": matched_groups,
        "rule_backed_groups": rule_backed_groups,
        "matched_term_count": term_count,
        "max_rule_signal_severity": round(max_severity, 3),
        "profile_confidence": _profile_confidence(matched_terms, rule_backed_groups, bool(profile["rule_corpus_available"])),
    }


def evidence_signal_profile(text: str, *, evidence_path: Path | None = None) -> dict[str, Any]:
    """Match scenario terms against themes confirmed in the processed Knowledge-Evidence Context corpus."""

    profile = _evidence_corpus_profile(str(evidence_path or DEFAULT_4B_EVIDENCE_PATH))
    matched_terms, evidence_backed_groups = _match_groups(
        text,
        EVIDENCE_GROUP_TERMS,
        profile["supported_groups"],
    )
    matched_groups = sorted(matched_terms)
    term_count = sum(len(items) for items in matched_terms.values())
    evidence_density = len(evidence_backed_groups) / len(EVIDENCE_GROUP_TERMS) if EVIDENCE_GROUP_TERMS else 0.0
    return {
        "stage": "safe_router_4b_evidence_signal_profile_v2",
        "evidence_corpus_available": bool(profile["evidence_corpus_available"]),
        "evidence_chunk_count": int(profile["evidence_chunk_count"]),
        "evidence_corpus_path": profile["evidence_corpus_path"],
        "matched_terms": matched_terms,
        "matched_groups": matched_groups,
        "evidence_backed_groups": evidence_backed_groups,
        "matched_term_count": term_count,
        "evidence_density": round(evidence_density, 3),
        "profile_confidence": _profile_confidence(matched_terms, evidence_backed_groups, bool(profile["evidence_corpus_available"])),
    }


def safe_router_signal_profile(text: str) -> dict[str, Any]:
    """Combined Stage-1 corpus signal profile for SAFE-Router pre-routing."""

    rule_profile = rule_signal_profile(text)
    evidence_profile = evidence_signal_profile(text)
    return {
        "stage": "safe_router_stage_1_signal_profile_v2",
        "rule_signal_profile": rule_profile,
        "evidence_signal_profile": evidence_profile,
        "rule_backed_groups": rule_profile.get("rule_backed_groups", []),
        "evidence_backed_groups": evidence_profile.get("evidence_backed_groups", []),
        "corpus_backed_theme_count": len(rule_profile.get("rule_backed_groups", []))
        + len(evidence_profile.get("evidence_backed_groups", [])),
        "max_profile_confidence": max(
            float(rule_profile.get("profile_confidence") or 0.0),
            float(evidence_profile.get("profile_confidence") or 0.0),
        ),
        "max_rule_signal_severity": rule_profile.get("max_rule_signal_severity", 0.0),
    }


__all__ = [
    "rule_signal_profile",
    "evidence_signal_profile",
    "safe_router_signal_profile",
]
