from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_4B_EVIDENCE_PATH = REPO_ROOT / "data" / "processed" / "4B_fire_kg_graphrag" / "evidence_chunks.jsonl"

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
        "public assembly",
        "workplace",
        "warehouse",
    ),
}


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").lower()


def _read_evidence_rows(path: Path) -> tuple[int, str]:
    if not path.exists():
        return 0, ""

    chunk_count = 0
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
            chunk_count += 1
            fragments.extend(str(row.get(key) or "") for key in ("title", "source_title", "text", "content"))
    return chunk_count, _normalize_text(" ".join(fragments))


@lru_cache(maxsize=4)
def _corpus_profile(path_text: str = str(DEFAULT_4B_EVIDENCE_PATH)) -> dict[str, Any]:
    path = Path(path_text)
    chunk_count, corpus_text = _read_evidence_rows(path)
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


def evidence_signal_profile(text: str, *, evidence_path: Path | None = None) -> dict[str, Any]:
    """Match scenario terms against themes confirmed in the processed 4B corpus."""

    profile = _corpus_profile(str(evidence_path or DEFAULT_4B_EVIDENCE_PATH))
    normalized = _normalize_text(text)
    matched_terms: dict[str, list[str]] = {}
    evidence_backed_groups: list[str] = []

    for group, terms in EVIDENCE_GROUP_TERMS.items():
        matches = [term for term in terms if _normalize_text(term) in normalized]
        if matches:
            matched_terms[group] = matches
            if group in profile["supported_groups"]:
                evidence_backed_groups.append(group)

    return {
        "stage": "safe_router_4b_evidence_signal_profile_v1",
        "evidence_corpus_available": bool(profile["evidence_corpus_available"]),
        "evidence_chunk_count": int(profile["evidence_chunk_count"]),
        "evidence_corpus_path": profile["evidence_corpus_path"],
        "matched_terms": matched_terms,
        "evidence_backed_groups": sorted(evidence_backed_groups),
    }
