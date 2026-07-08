from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_4A_RULE_DIR = REPO_ROOT / "data" / "processed" / "4A_cag_rules"
DEFAULT_4B_EVIDENCE_PATH = REPO_ROOT / "data" / "processed" / "4B_fire_kg_graphrag" / "evidence_chunks.jsonl"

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
        "opening",
        "actuation",
    ),
    "fire_and_smoke_rule": (
        "火灾",
        "起火",
        "明火",
        "浓烟",
        "烟气",
        "排烟",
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
        "electrical",
        "battery",
        "power isolation",
    ),
    "evacuation_and_life_safety_rule": (
        "疏散",
        "撤离",
        "安全出口",
        "疏散通道",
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

EVIDENCE_GROUP_TERMS: dict[str, tuple[str, ...]] = {
    "evacuation_or_life_safety": (
        "疏散",
        "撤离",
        "逃生",
        "生命通道",
        "安全出口",
        "疏散通道",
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
        "被杂物占用",
        "堵塞",
        "封锁",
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
        "electrical",
        "battery",
        "power",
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
        "rule_corpus_dir": str(rule_dir),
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
        "evidence_corpus_path": str(path),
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


def rule_signal_profile(text: str, *, rule_dir: Path | None = None) -> dict[str, Any]:
    """Match scenario terms against 4A rule / safety corpus themes."""

    profile = _rule_corpus_profile(str(rule_dir or DEFAULT_4A_RULE_DIR))
    matched_terms, rule_backed_groups = _match_groups(
        text,
        RULE_GROUP_TERMS,
        profile["supported_groups"],
    )
    return {
        "stage": "safe_router_4a_rule_signal_profile_v1",
        "rule_corpus_available": bool(profile["rule_corpus_available"]),
        "rule_record_count": int(profile["rule_record_count"]),
        "rule_corpus_dir": profile["rule_corpus_dir"],
        "matched_terms": matched_terms,
        "rule_backed_groups": rule_backed_groups,
    }


def evidence_signal_profile(text: str, *, evidence_path: Path | None = None) -> dict[str, Any]:
    """Match scenario terms against themes confirmed in the processed 4B corpus."""

    profile = _evidence_corpus_profile(str(evidence_path or DEFAULT_4B_EVIDENCE_PATH))
    matched_terms, evidence_backed_groups = _match_groups(
        text,
        EVIDENCE_GROUP_TERMS,
        profile["supported_groups"],
    )
    return {
        "stage": "safe_router_4b_evidence_signal_profile_v1",
        "evidence_corpus_available": bool(profile["evidence_corpus_available"]),
        "evidence_chunk_count": int(profile["evidence_chunk_count"]),
        "evidence_corpus_path": profile["evidence_corpus_path"],
        "matched_terms": matched_terms,
        "evidence_backed_groups": evidence_backed_groups,
    }


def safe_router_signal_profile(text: str) -> dict[str, Any]:
    """Combined Stage-1 corpus signal profile for SAFE-Router pre-routing."""

    rule_profile = rule_signal_profile(text)
    evidence_profile = evidence_signal_profile(text)
    return {
        "stage": "safe_router_stage_1_signal_profile_v1",
        "rule_signal_profile": rule_profile,
        "evidence_signal_profile": evidence_profile,
        "rule_backed_groups": rule_profile.get("rule_backed_groups", []),
        "evidence_backed_groups": evidence_profile.get("evidence_backed_groups", []),
        "corpus_backed_theme_count": len(rule_profile.get("rule_backed_groups", []))
        + len(evidence_profile.get("evidence_backed_groups", [])),
    }


__all__ = [
    "rule_signal_profile",
    "evidence_signal_profile",
    "safe_router_signal_profile",
]
