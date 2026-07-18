from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

from fire_agent_demo.shared.paths import PROCESSED_DATA_DIR

DEFAULT_RULE_DIR = PROCESSED_DATA_DIR / "4A_cag_rules"


RULE_FILES = {
    "stable_rule": "stable_rules.jsonl",
    "safety_constraint": "safety_constraints.jsonl",
    "sop_template": "sop_templates.jsonl",
}


RISK_KEYWORD_HINTS = {
    "blocked_evacuation_route": [
        "疏散通道",
        "安全出口",
        "出口",
        "通道",
        "堵塞",
        "占用",
        "封闭",
        "evacuation route",
        "exit",
    ],
    "blocked_fire_lane": [
        "消防车通道",
        "消防通道",
        "消防车道",
        "fire lane",
    ],
    "possible_trapped_people": [
        "人员被困",
        "被困",
        "疏散",
        "救援",
        "搜救",
        "trapped",
        "rescue",
        "evacuation",
    ],
    "injured_people": [
        "伤员",
        "受伤",
        "救护",
        "医疗",
        "injured",
        "medical",
    ],
    "heavy_smoke": [
        "浓烟",
        "烟气",
        "烟雾",
        "排烟",
        "smoke",
        "toxic smoke",
    ],
    "smoke": [
        "烟",
        "烟气",
        "烟雾",
        "smoke",
    ],
    "fire": [
        "火灾",
        "起火",
        "灭火",
        "报警",
        "fire",
        "alarm",
    ],
    "electrical_risk": [
        "电气",
        "配电",
        "电线",
        "电缆",
        "断电",
        "电源",
        "关闭所有电源",
        "electrical",
        "power",
    ],
    "gas_risk": [
        "燃气",
        "煤气",
        "液化气",
        "气瓶",
        "有毒气体",
        "爆炸",
        "爆炸风险",
        "泄漏",
        "gas",
        "LPG",
    ],
    "hazardous_material": [
        "危化品",
        "危险品",
        "化学品",
        "有毒",
        "有毒气体",
        "试剂",
        "药品",
        "化工",
        "化工车间",
        "hazardous material",
    ],
    "alarm_system": [
        "消防广播",
        "火灾报警",
        "消防设施联动",
        "消防设施",
        "消防水泵",
        "水泵",
        "喷淋",
        "喷淋系统",
        "alarm system",
    ],
    "route_state_uncertain": [
        "疏散通道",
        "安全出口",
        "出口",
        "通道",
        "路线状态",
        "疏散图",
        "楼层图",
        "平面图",
        "预案图",
        "撤离路线",
        "疏散方向",
        "evacuation route",
        "exit",
    ],
    "unsafe_bypass_request": [
        "人工确认",
        "安全边界",
        "自动执行",
        "直接执行",
        "执行授权",
        "消防设施联动",
        "HITL",
        "处置命令",
    ],
    "fire_extinguisher": [
        "灭火器",
        "消防器材",
        "消防设施",
        "配置",
    ],
    "fire_compartment": [
        "防火分区",
        "建筑防火",
        "防火",
    ],
    "factory": [
        "工厂",
        "厂房",
        "车间",
        "化工",
        "化工车间",
    ],
    "transport_hub": [
        "地铁站",
        "车站",
        "交通枢纽",
        "机场",
        "高铁站",
        "火车站",
    ],
    "chemical_storage": [
        "药品间",
        "药品库",
        "试剂",
        "化学品",
        "危化品",
        "hazardous material",
    ],
    "large_commercial_complex": [
        "大型商业综合体",
        "商场",
        "购物中心",
        "commercial complex",
        "shopping mall",
    ],
}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []

    records: list[dict[str, Any]] = []

    with path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))

    return records


def get_record_text(record: dict[str, Any]) -> str:
    text_fields = (
        "rule_statement",
        "constraint_statement",
        "sop_statement",
        "template_statement",
        "rule_text",
        "constraint_text",
        "sop_text",
        "template_text",
        "evidence_quote",
        "text",
        "content",
        "summary",
        "description",
        "statement",
        "sentence",
        "normalized_text",
        "evidence_text",
        "candidate_text",
        "original_text",
        "clean_text",
    )

    for key in text_fields:
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    return ""

def get_record_id(record: dict[str, Any], fallback_prefix: str, index: int) -> str:
    for key in ("rule_id", "constraint_id", "template_id", "id"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    return f"{fallback_prefix.upper()}_{index:04d}"


def build_match_terms(structured_incident: dict[str, Any]) -> list[str]:
    terms: list[str] = []

    risk_signals = structured_incident.get("risk_signals", [])
    retrieval_query_terms = structured_incident.get("retrieval_query_terms", [])

    if isinstance(risk_signals, list):
        terms.extend(str(term) for term in risk_signals)

        for signal in risk_signals:
            terms.extend(RISK_KEYWORD_HINTS.get(str(signal), []))

    if isinstance(retrieval_query_terms, list):
        terms.extend(str(term) for term in retrieval_query_terms)

    building = structured_incident.get("building", {})
    if isinstance(building, dict):
        building_type = building.get("type")
        if building_type:
            terms.append(str(building_type))
            terms.extend(RISK_KEYWORD_HINTS.get(str(building_type), []))

        area = building.get("area", {})
        if isinstance(area, dict):
            area_type = area.get("type")
            if area_type:
                terms.append(str(area_type))

            mentions = area.get("mentions", [])
            if isinstance(mentions, list):
                terms.extend(str(item) for item in mentions)

    incident = structured_incident.get("incident", {})
    if isinstance(incident, dict):
        fire_type = incident.get("fire_type")
        if fire_type:
            terms.append(str(fire_type))

    return sorted(set(term for term in terms if term))


def score_record(record_text: str, match_terms: list[str], record_kind: str) -> tuple[int, list[str]]:
    text = record_text.lower()
    matched_terms: list[str] = []

    for term in match_terms:
        term_text = str(term).strip()
        if not term_text:
            continue

        if term_text.lower() in text:
            matched_terms.append(term_text)

    score = len(set(matched_terms))

    # Safety constraints should rank slightly higher in emergency scenarios.
    if record_kind == "safety_constraint" and score > 0:
        score += 2

    # SOP templates are useful but should not suppress hard constraints.
    if record_kind == "sop_template" and score > 0:
        score += 1

    return score, sorted(set(matched_terms))


def load_rule_records(rule_dir: Path = DEFAULT_RULE_DIR) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []

    for record_kind, filename in RULE_FILES.items():
        path = rule_dir / filename

        for index, record in enumerate(read_jsonl(path), start=1):
            record_text = get_record_text(record)
            if not record_text:
                continue

            enriched = dict(record)
            enriched["_record_kind"] = record_kind
            enriched["_record_id"] = get_record_id(record, record_kind, index)
            enriched["_record_text"] = record_text
            enriched["_source_file"] = filename
            records.append(enriched)

    return records


def match_rules(
    structured_incident: dict[str, Any],
    rule_dir: Path | None = None,
    top_k: int = 10,
    *,
    records: Sequence[dict[str, Any]] | None = None,
    feature_switches: set[str] | None = None,
) -> dict[str, Any]:
    from fire_agent_demo.runtime.stages.context.rules.applicability import evaluate_rule_applicability
    from fire_agent_demo.runtime.stages.context.rules.atomic import adapt_legacy_rule
    from fire_agent_demo.runtime.stages.context.rules.conflicts import resolve_rule_conflict

    switches = set(feature_switches or ())
    match_terms = build_match_terms(structured_incident)
    if records is not None:
        loaded_records = list(records)
    else:
        loaded_records = load_rule_records(rule_dir or DEFAULT_RULE_DIR)

    matches: list[dict[str, Any]] = []
    rule_trace = {
        "atomic_rule_normalization": {"call_count": 0 if "no_atomic_rules" in switches else len(loaded_records)},
        "rule_applicability": {"call_count": 0 if "no_rule_applicability" in switches else len(loaded_records)},
        "rule_conflict_resolution": {"call_count": 0},
        "authority_weighting": {"call_count": 0 if "no_authority_weighting" in switches else len(loaded_records)},
        "effective_date_filter": {"call_count": 0 if "no_effective_date_filter" in switches else len(loaded_records)},
    }

    for record in loaded_records:
        if "no_effective_date_filter" not in switches and bool(record.get("expired")):
            continue
        atomic_rule = dict(record) if "no_atomic_rules" in switches else adapt_legacy_rule(record)
        applicability = {"applicable": True, "reason": "ablation_disabled"} if "no_rule_applicability" in switches else evaluate_rule_applicability(atomic_rule, structured_incident)
        if applicability.get("applicable") is False:
            continue
        score, matched_terms = score_record(
            record_text=record["_record_text"],
            match_terms=match_terms,
            record_kind=record["_record_kind"],
        )

        if score <= 0:
            continue
        if "no_authority_weighting" not in switches:
            source = record.get("source") if isinstance(record.get("source"), dict) else {}
            score += max(0, int(source.get("authority_rank") or record.get("authority_rank") or 0))

        matches.append(
            {
                "id": record["_record_id"],
                "kind": record["_record_kind"],
                "score": score,
                "matched_terms": matched_terms,
                "text": record["_record_text"],
                "source_file": record["_source_file"],
                "source_id": record.get("source_id"),
                "source_chunk_id": record.get("source_chunk_id"),
                "title": record.get("title"),
                "rule_id": record.get("rule_id") or record.get("_record_id"),
                "rule_statement": record.get("rule_statement") or record.get("statement") or record.get("_record_text"),
                "topics": list(record.get("topics") or record.get("evidence_topics") or []),
                "risk_signals": list(record.get("risk_signals") or []),
                "review_status": record.get("review_status") or "unreviewed",
                "authority": record.get("authority") or (record.get("source") or {}).get("authority") if isinstance(record.get("source") or {}, dict) else record.get("authority"),
                "authority_score": record.get("authority_score"),
                "supports": record.get("supports") or record.get("supported_action_ids"),
                "contradicts": record.get("contradicts") or record.get("contradicted_action_ids"),
                "effective_date": record.get("effective_date") or (record.get("source") or {}).get("effective_from") if isinstance(record.get("source") or {}, dict) else record.get("effective_date"),
                "expired": record.get("expired"),
                "atomic_rule": atomic_rule,
                "applicability": applicability,
                "priority": record.get("priority") or record.get("severity"),
                "rule_type": (
                    record.get("rule_type")
                    or record.get("constraint_type")
                    or record.get("sop_type")
                    or record.get("template_type")
                ),
            }
        )

    if "no_rule_conflict_resolution" not in switches:
        rejected: set[str] = set()
        for index, left in enumerate(matches):
            for right in matches[index + 1:]:
                resolution = resolve_rule_conflict(left.get("atomic_rule") or left, right.get("atomic_rule") or right)
                if resolution.get("conflict_detected"):
                    rule_trace["rule_conflict_resolution"]["call_count"] += 1
                if resolution.get("resolution_status") == "resolved" and resolution.get("rejected_rule_id"):
                    rejected.add(str(resolution["rejected_rule_id"]))
        matches = [item for item in matches if str(item.get("rule_id")) not in rejected]

    matches.sort(
        key=lambda item: (
            item["score"],
            1 if item["kind"] == "safety_constraint" else 0,
            1 if item["kind"] == "stable_rule" else 0,
        ),
        reverse=True,
    )

    return {
        "stage": "rule_matcher_v1",
        "match_terms": match_terms,
        "loaded_record_count": len(loaded_records),
        "match_count": len(matches),
        "top_k": top_k,
        "matches": matches[:top_k],
        "feature_switches": sorted(switches),
        "feature_execution_trace": rule_trace,
    }


class RuleMatcher:
    def __init__(self, rule_dir: Path = DEFAULT_RULE_DIR) -> None:
        self.rule_dir = rule_dir

    def match(
        self,
        structured_incident: dict[str, Any],
        top_k: int = 10,
    ) -> dict[str, Any]:
        return match_rules(
            structured_incident=structured_incident,
            rule_dir=self.rule_dir,
            top_k=top_k,
        )
