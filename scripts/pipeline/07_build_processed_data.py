from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


PROJECT_ROOT = Path(__file__).resolve().parents[2]

CHUNKS_PATH = PROJECT_ROOT / "data" / "interim" / "cleaned_chunks" / "chunks.jsonl"

OUT_4A = PROJECT_ROOT / "data" / "processed" / "4A_cag_rules"
OUT_4B = PROJECT_ROOT / "data" / "processed" / "4B_fire_kg_graphrag"
OUT_4C = PROJECT_ROOT / "data" / "processed" / "4C_dynamic_tools"

for out_dir in [OUT_4A, OUT_4B, OUT_4C]:
    out_dir.mkdir(parents=True, exist_ok=True)


# =========================
# Basic IO
# =========================

def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []

    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue

            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at {path}, line {line_no}") from exc

    return records


def write_jsonl(records: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_json(obj: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


# =========================
# Source metadata inference
# =========================

def infer_title_from_source_id(source_id: str | None) -> str:
    sid = source_id or ""

    title_map = {
        "SRC_REG_001": "中华人民共和国消防法",
        "SRC_REG_002": "机关、团体、企业、事业单位消防安全管理规定",
        "SRC_REG_003": "大型商业综合体消防安全管理规则",
        "SCDF_CERT": "SCDF Company Emergency Response Team",
        "SCDF_Emergency_Response_Plan": "SCDF Emergency Response Plan",
        "SCDF_Fire_Code_2023": "SCDF Fire Code 2023",
    }

    for prefix, title in title_map.items():
        if sid.startswith(prefix):
            return title

    case_title_map = {
        "SRC_CASE_001": "江西新余佳乐苑临街店铺“1·24”特别重大火灾事故整改和防范措施落实情况评估报告",
        "SRC_CASE_002": "宁夏银川富洋烧烤店“6·21”特别重大燃气爆炸事故整改和防范措施落实情况评估报告",
        "SRC_CASE_003": "北京丰台长峰医院“4·18”重大火灾事故整改和防范措施落实情况评估报告",
        "SRC_CASE_004": "河南安阳市凯信达商贸有限公司“11·21”特别重大火灾事故整改和防范措施落实情况评估报告",
        "SRC_CASE_005": "江西新余佳乐苑临街店铺“1·24”特别重大火灾事故调查报告",
        "SRC_CASE_006": "宁夏银川富洋烧烤店“6·21”特别重大燃气爆炸事故调查报告",
        "SRC_CASE_007": "北京丰台长峰医院“4·18”重大火灾事故调查报告",
        "SRC_CASE_008": "河南安阳市凯信达商贸有限公司“11·21”特别重大火灾事故调查报告",
    }

    for prefix, title in case_title_map.items():
        if sid.startswith(prefix):
            return title

    return sid or "Unknown Document"


def infer_source_type(chunk: dict[str, Any]) -> str:
    source_id = (chunk.get("source_id") or "").lower()
    title = (
        chunk.get("title")
        or chunk.get("source_title")
        or chunk.get("document_title")
        or ""
    )
    title = str(title).lower()

    raw = (
        chunk.get("source_type")
        or chunk.get("category")
        or chunk.get("doc_type")
        or ""
    )
    raw = str(raw).lower()

    combined = f"{source_id} {title} {raw}"

    if source_id.startswith("src_case"):
        return "case"

    if source_id.startswith("src_reg"):
        return "regulation"

    if source_id.startswith("scdf_fire_code_2023"):
        return "regulation"

    if source_id.startswith("scdf_cert"):
        return "sop"

    if source_id.startswith("scdf_emergency_response_plan"):
        return "sop"

    if "事故" in combined or "调查报告" in combined:
        return "case"

    if "消防法" in combined or "规定" in combined or "规则" in combined:
        return "regulation"

    if "fire_code" in combined or "fire code" in combined:
        return "regulation"

    if "emergency_response_plan" in combined or "erp" in combined or "cert" in combined:
        return "sop"

    return raw or "unknown"


def infer_source_group(source_id: str | None) -> str:
    sid = source_id or ""

    if sid.startswith("SRC_CASE_"):
        return sid.split("_PDF")[0]

    if sid.startswith("SRC_REG_"):
        return sid

    if sid.startswith("SCDF_CERT"):
        return "SCDF_CERT"

    if sid.startswith("SCDF_Emergency_Response_Plan"):
        return "SCDF_Emergency_Response_Plan"

    if sid.startswith("SCDF_Fire_Code_2023"):
        return "SCDF_Fire_Code_2023"

    return sid or "unknown_source"


# =========================
# Evidence chunks
# =========================

def get_chunk_text(chunk: dict[str, Any]) -> str:
    return str(
        chunk.get("text")
        or chunk.get("content")
        or chunk.get("chunk_text")
        or ""
    ).strip()


def normalize_evidence_chunks(raw_chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    evidence_chunks: list[dict[str, Any]] = []
    seen_chunk_ids: set[str] = set()

    for index, chunk in enumerate(raw_chunks, start=1):
        text = get_chunk_text(chunk)

        if len(text) < 30:
            continue

        quality_status = chunk.get("quality_status")
        if quality_status and quality_status not in {"ready", "review"}:
            continue

        chunk_id = chunk.get("chunk_id") or f"CHUNK_{index:06d}"
        chunk_id = str(chunk_id)

        if chunk_id in seen_chunk_ids:
            chunk_id = f"{chunk_id}_DUP_{index:06d}"

        seen_chunk_ids.add(chunk_id)

        source_id = chunk.get("source_id")
        source_id = str(source_id) if source_id is not None else None

        title = (
            chunk.get("title")
            or chunk.get("source_title")
            or chunk.get("document_title")
            or infer_title_from_source_id(source_id)
        )

        source_type = infer_source_type(chunk)

        language = chunk.get("language")
        if not language:
            language = infer_language(text)

        record = {
            "chunk_id": chunk_id,
            "source_id": source_id,
            "source_group": infer_source_group(source_id),
            "source_type": source_type,
            "title": title,
            "section": chunk.get("section") or chunk.get("chapter") or chunk.get("heading"),
            "article_no": chunk.get("article_no"),
            "page_start": chunk.get("page_start") or chunk.get("page_number"),
            "page_end": chunk.get("page_end") or chunk.get("page_number"),
            "text": text,
            "language": language,
            "quality_status": quality_status or "ready",
            "content_sha256": chunk.get("content_sha256"),
            "char_count": chunk.get("char_count") or len(text),
            "token_estimate": chunk.get("token_estimate"),
            "source_url": chunk.get("source_url"),
            "access_date": chunk.get("access_date"),
            "tags": chunk.get("tags") or [],
            "entities": chunk.get("entities") or [],
        }

        evidence_chunks.append(record)

    return evidence_chunks


def infer_language(text: str) -> str:
    zh_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    en_chars = len(re.findall(r"[A-Za-z]", text))

    if zh_chars > en_chars:
        return "zh"

    if en_chars > zh_chars:
        return "en"

    return "mixed"


# =========================
# Rule extraction
# =========================

RULE_TRIGGER_WORDS_ZH = [
    "应当",
    "必须",
    "不得",
    "禁止",
    "严禁",
    "不应",
    "不准许",
    "应保持",
    "应确保",
    "应立即",
    "至少",
    "需",
    "需要",
    "宜",
]

RULE_TRIGGER_WORDS_EN = [
    "shall",
    "must",
    "should",
    "required",
    "prohibited",
    "ensure",
    "maintain",
    "immediately",
    "at least",
    "need to",
    "needs to",
]

SAFETY_KEYWORDS_ZH = [
    "不得",
    "禁止",
    "严禁",
    "不应",
    "不准许",
    "不得占用",
    "不得堵塞",
    "不得封闭",
    "不应占用",
    "不应堵塞",
    "不应遮挡",
    "不准许堆放",
    "不准许设置",
    "不准许使用",
    "不得损坏",
    "不得挪用",
    "不得擅自拆除",
    "不得停用",
    "不能确保消防安全",
    "严重危及人身安全",
    "影响疏散",
    "影响逃生",
    "影响灭火救援",
]

SAFETY_KEYWORDS_EN = [
    "prohibited",
    "must not",
    "shall not",
    "should not",
    "not allowed",
    "serious safety breach",
    "obstruct",
    "blocked",
    "unsafe",
]

SOP_KEYWORDS_EN = [
    "evacuation",
    "alarm",
    "drill",
    "procedure",
    "response",
    "fire safety manager",
    "assembly area",
    "emergency response",
    "communication",
    "rescue",
    "search and rescue",
    "incident command",
    "site main controller",
    "site incident controller",
    "CERT",
    "SCDF",
]

SOP_KEYWORDS_ZH = [
    "应急疏散",
    "灭火",
    "报警",
    "疏散",
    "演练",
    "预案",
    "救援",
    "组织",
    "引导",
]

EXCLUDE_FOR_RULES = [
    "medical_form",
    "medical form",
    "certificate_of_fitness",
    "certificate of fitness",
    "self_assessment",
    "self assessment",
    "fitness_declaration",
    "fitness declaration",
    "information_for_doctors",
    "information for doctors",
    "accredited_training_organisations",
    "accredited training organisations",
    "list_of_accredited",
    "course_medical",
]


def should_exclude_from_rules(chunk: dict[str, Any]) -> bool:
    source_id = str(chunk.get("source_id") or "").lower()
    title = str(chunk.get("title") or "").lower()
    combined = f"{source_id} {title}"

    return any(pattern in combined for pattern in EXCLUDE_FOR_RULES)


def split_rule_units(text: str) -> list[str]:
    """
    Turn a long chunk into smaller atomic rule candidates.

    This does not try to perfectly parse laws. It just avoids storing a whole
    1200-character chunk as one rule.
    """

    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"\n{2,}", "\n", normalized)

    rough_parts = re.split(r"[。；;]\s*|\n+", normalized)

    units: list[str] = []

    for part in rough_parts:
        part = part.strip(" \t,，。；;:")

        if not part:
            continue

        # Remove obvious table-of-contents fragments.
        if re.search(r"\.{5,}\s*\d+$", part):
            continue

        # Avoid pure page headers or very short fragments.
        if len(part) < 12:
            continue

        # Very long fragments are split by Chinese/English commas as fallback.
        if len(part) > 450:
            sub_parts = re.split(r"[，,]\s*", part)
            buffer = ""

            for sub in sub_parts:
                sub = sub.strip()
                if not sub:
                    continue

                if len(buffer) + len(sub) <= 260:
                    buffer = f"{buffer}，{sub}" if buffer else sub
                else:
                    if len(buffer) >= 12:
                        units.append(buffer)
                    buffer = sub

            if len(buffer) >= 12:
                units.append(buffer)
        else:
            units.append(part)

    return units


def is_rule_unit(unit: str, language: str) -> bool:
    lower = unit.lower()

    if language == "zh":
        return any(word in unit for word in RULE_TRIGGER_WORDS_ZH)

    if language == "en":
        return any(word in lower for word in RULE_TRIGGER_WORDS_EN)

    return (
        any(word in unit for word in RULE_TRIGGER_WORDS_ZH)
        or any(word in lower for word in RULE_TRIGGER_WORDS_EN)
    )


def is_safety_constraint_unit(unit: str, language: str) -> bool:
    lower = unit.lower()

    if language == "zh":
        return any(word in unit for word in SAFETY_KEYWORDS_ZH)

    if language == "en":
        return any(word in lower for word in SAFETY_KEYWORDS_EN)

    return (
        any(word in unit for word in SAFETY_KEYWORDS_ZH)
        or any(word in lower for word in SAFETY_KEYWORDS_EN)
    )


def classify_rule_type(unit: str) -> str:
    lower = unit.lower()

    if any(word in unit for word in ["不得", "禁止", "严禁", "不应", "不准许"]) or any(
        word in lower for word in ["prohibited", "must not", "shall not", "not allowed"]
    ):
        return "prohibition"

    if any(word in unit for word in ["至少", "每年", "每日", "每半年", "每月", "每季度"]) or "at least" in lower:
        return "frequency_requirement"

    if any(word in unit for word in ["立即", "及时", "迅速"]) or "immediately" in lower:
        return "emergency_action"

    if any(word in unit for word in ["应当", "必须", "需", "需要"]) or any(
        word in lower for word in ["shall", "must", "required", "need to", "needs to"]
    ):
        return "responsibility"

    return "general_rule"


def infer_rule_subject(unit: str) -> str | None:
    subject_keywords = [
        "疏散通道",
        "安全出口",
        "消防车通道",
        "消防设施",
        "灭火器材",
        "消防控制室",
        "防火门",
        "防火卷帘",
        "动火作业",
        "明火作业",
        "燃气",
        "电气线路",
        "消防演练",
        "消防安全培训",
        "应急疏散预案",
        "火灾隐患",
        "人员密集场所",
        "公众聚集场所",
        "消防安全责任人",
        "消防安全管理人",
        "CERT",
        "evacuation",
        "alarm",
        "assembly area",
        "SCDF",
    ]

    lower = unit.lower()

    for keyword in subject_keywords:
        if keyword.lower() in lower:
            return keyword

    return None


def infer_priority(unit: str) -> str:
    high_markers = [
        "严禁",
        "禁止",
        "不得",
        "不准许",
        "立即",
        "火灾时",
        "人员密集场所",
        "疏散通道",
        "安全出口",
        "消防车通道",
        "serious safety breach",
        "immediately",
        "evacuation",
    ]

    lower = unit.lower()

    if any(marker.lower() in lower for marker in high_markers):
        return "high"

    return "medium"


def build_stable_rules(
    evidence_chunks: list[dict[str, Any]],
    max_rules: int = 250,
    max_constraints: int = 120,
    max_sop_templates: int = 100,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:

    stable_rules: list[dict[str, Any]] = []
    safety_constraints: list[dict[str, Any]] = []
    sop_templates: list[dict[str, Any]] = []

    seen_rule_keys: set[tuple[str | None, str]] = set()
    seen_constraint_keys: set[tuple[str | None, str]] = set()
    seen_sop_keys: set[tuple[str | None, str]] = set()

    for chunk in evidence_chunks:
        if should_exclude_from_rules(chunk):
            continue

        source_type = chunk["source_type"]
        language = chunk["language"]
        text = chunk["text"]

        if source_type not in {"regulation", "sop"}:
            continue

        units = split_rule_units(text)

        for unit in units:
            rule_key = (chunk.get("source_id"), unit)

            if rule_key in seen_rule_keys:
                continue

            if is_rule_unit(unit, language):
                seen_rule_keys.add(rule_key)

                stable_rules.append(
                    {
                        "rule_id": f"RULE_{len(stable_rules) + 1:04d}",
                        "rule_type": classify_rule_type(unit),
                        "source_chunk_id": chunk["chunk_id"],
                        "source_id": chunk["source_id"],
                        "source_group": chunk["source_group"],
                        "title": chunk["title"],
                        "language": language,
                        "subject": infer_rule_subject(unit),
                        "rule_statement": unit,
                        "evidence_quote": unit[:220],
                        "page_start": chunk.get("page_start"),
                        "page_end": chunk.get("page_end"),
                        "priority": infer_priority(unit),
                        "requires_human_confirmation": False,
                        "review_status": "candidate",
                    }
                )

            constraint_key = (chunk.get("source_id"), unit)

            if constraint_key not in seen_constraint_keys and is_safety_constraint_unit(unit, language):
                seen_constraint_keys.add(constraint_key)

                safety_constraints.append(
                    {
                        "constraint_id": f"SAFETY_{len(safety_constraints) + 1:04d}",
                        "constraint_type": classify_rule_type(unit),
                        "source_chunk_id": chunk["chunk_id"],
                        "source_id": chunk["source_id"],
                        "source_group": chunk["source_group"],
                        "title": chunk["title"],
                        "language": language,
                        "subject": infer_rule_subject(unit),
                        "constraint_statement": unit,
                        "evidence_quote": unit[:220],
                        "page_start": chunk.get("page_start"),
                        "page_end": chunk.get("page_end"),
                        "severity": "high",
                        "requires_human_confirmation": True,
                        "review_status": "candidate",
                    }
                )

            if source_type == "sop":
                lower_unit = unit.lower()
                sop_match = (
                    any(word in lower_unit for word in SOP_KEYWORDS_EN)
                    or any(word in unit for word in SOP_KEYWORDS_ZH)
                )

                sop_key = (chunk.get("source_id"), unit)

                if sop_match and sop_key not in seen_sop_keys:
                    seen_sop_keys.add(sop_key)

                    sop_templates.append(
                        {
                            "sop_id": f"SOP_{len(sop_templates) + 1:04d}",
                            "source_chunk_id": chunk["chunk_id"],
                            "source_id": chunk["source_id"],
                            "source_group": chunk["source_group"],
                            "title": chunk["title"],
                            "language": language,
                            "scenario": "fire_emergency",
                            "role": infer_sop_role(unit),
                            "step_statement": unit,
                            "evidence_quote": unit[:220],
                            "page_start": chunk.get("page_start"),
                            "page_end": chunk.get("page_end"),
                            "review_status": "candidate",
                        }
                    )

    return (
        stable_rules[:max_rules],
        safety_constraints[:max_constraints],
        sop_templates[:max_sop_templates],
    )


def infer_sop_role(unit: str) -> str | None:
    lower = unit.lower()

    role_patterns = {
        "Fire Safety Manager": ["fire safety manager", "fsm"],
        "CERT": ["cert", "company emergency response team"],
        "Site Main Controller": ["site main controller", "smc"],
        "Site Incident Controller": ["site incident controller", "sic"],
        "Response Team": ["response team", "ert"],
        "Evacuation Team": ["evacuation"],
        "消防安全责任人": ["消防安全责任人"],
        "消防安全管理人": ["消防安全管理人"],
        "消防控制室值班人员": ["消防控制室值班人员"],
        "保安人员": ["保安人员"],
    }

    for role, patterns in role_patterns.items():
        for pattern in patterns:
            if pattern.lower() in lower:
                return role

    return None


# =========================
# Candidate KG
# =========================

ENTITY_LEXICON = {
    # Facilities
    "疏散通道": "Facility",
    "安全出口": "Facility",
    "消防车通道": "Facility",
    "消防设施": "Equipment",
    "灭火器材": "Equipment",
    "消火栓": "Equipment",
    "室外消火栓": "Equipment",
    "防火门": "Facility",
    "防火卷帘": "Facility",
    "消防控制室": "Location",
    "火灾自动报警系统": "Equipment",
    "自动灭火系统": "Equipment",
    "应急照明": "Equipment",
    "疏散指示标志": "Equipment",
    "可燃气体探测报警装置": "Equipment",
    "防盗网": "Obstacle",
    "广告牌": "Obstacle",

    # Places
    "人员密集场所": "LocationType",
    "公众聚集场所": "LocationType",
    "大型商业综合体": "LocationType",
    "商业综合体": "LocationType",
    "医院": "LocationType",
    "商场": "LocationType",
    "餐饮场所": "LocationType",
    "仓库": "LocationType",
    "冷库": "LocationType",
    "地下室": "LocationType",
    "九小场所": "LocationType",
    "多业态混合生产经营场所": "LocationType",

    # Hazards
    "火灾隐患": "Hazard",
    "电气火灾": "FireType",
    "燃气爆炸": "FireType",
    "燃气泄漏": "Hazard",
    "明火作业": "Hazard",
    "动火作业": "Hazard",
    "电焊": "Hazard",
    "气焊": "Hazard",
    "电气线路": "Hazard",
    "聚氨酯泡沫": "Hazard",
    "挤塑板": "Hazard",
    "易燃气体": "Hazard",
    "有毒烟气": "Hazard",
    "静电放电": "IgnitionSource",
    "可燃材料": "Hazard",

    # Actions
    "报警": "Action",
    "疏散": "Action",
    "组织引导疏散": "Action",
    "扑救初起火灾": "Action",
    "防火巡查": "Action",
    "防火检查": "Action",
    "火灾隐患整改": "Action",
    "消防演练": "Action",
    "应急疏散预案": "SOP",
    "灭火和应急疏散预案": "SOP",
    "断电": "Action",
    "断气": "Action",
    "救援": "Action",

    # Roles
    "消防安全责任人": "Role",
    "消防安全管理人": "Role",
    "消防控制室值班人员": "Role",
    "保安人员": "Role",
    "专职消防队": "Role",
    "微型消防站": "Role",
    "CERT": "Role",
    "SCDF": "Organization",
    "SMC": "Role",
    "SIC": "Role",
    "Fire Safety Manager": "Role",
    "Site Main Controller": "Role",
    "Site Incident Controller": "Role",
    "Response Team": "Role",
}


RELATION_DESCRIPTIONS = {
    "requires_status": "The head entity should remain in a required state.",
    "requires_action": "The head entity requires the tail action.",
    "prohibits_action": "The head entity prohibits the tail action.",
    "requires_equipment": "The head entity requires equipment or resources.",
    "causes_risk": "The head entity may cause or increase the tail risk.",
    "affects_evacuation": "The head entity affects evacuation.",
    "requires_inspection": "The head entity requires inspection.",
    "requires_training": "The head entity requires training.",
    "has_responsibility": "The head role or organization has the tail responsibility.",
    "has_problem": "The case has the identified problem.",
    "has_cause": "The case has the identified cause.",
    "has_recommendation": "The case has the recommendation.",
    "supported_by": "The claim is supported by an evidence chunk.",
}


def extract_entities_from_text(text: str) -> list[dict[str, str]]:
    entities: list[dict[str, str]] = []

    lower_text = text.lower()

    for name, entity_type in ENTITY_LEXICON.items():
        if name.lower() in lower_text:
            entities.append(
                {
                    "name": name,
                    "entity_type": entity_type,
                }
            )

    return entities


def build_candidate_kg(
    evidence_chunks: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:

    entity_map: dict[tuple[str, str], dict[str, Any]] = {}
    relation_map: dict[str, dict[str, Any]] = {}
    triples: list[dict[str, Any]] = []

    def get_entity_id(name: str, entity_type: str) -> str:
        key = (name, entity_type)

        if key not in entity_map:
            entity_id = f"ENT_{len(entity_map) + 1:05d}"
            entity_map[key] = {
                "entity_id": entity_id,
                "name": name,
                "entity_type": entity_type,
                "aliases": [],
                "source_chunk_ids": [],
                "review_status": "candidate",
            }

        return entity_map[key]["entity_id"]

    def get_relation_id(name: str) -> str:
        if name not in relation_map:
            relation_map[name] = {
                "relation_id": f"REL_{len(relation_map) + 1:04d}",
                "name": name,
                "description": RELATION_DESCRIPTIONS.get(name, ""),
            }

        return relation_map[name]["relation_id"]

    def add_triple(
        head: str,
        relation: str,
        tail: str,
        source_chunk_id: str,
        head_type: str = "Concept",
        tail_type: str = "Concept",
        confidence: float = 0.65,
    ) -> None:
        head_id = get_entity_id(head, head_type)
        tail_id = get_entity_id(tail, tail_type)
        relation_id = get_relation_id(relation)

        triples.append(
            {
                "triple_id": f"TRIPLE_{len(triples) + 1:05d}",
                "head_entity_id": head_id,
                "relation_id": relation_id,
                "tail_entity_id": tail_id,
                "head": head,
                "relation": relation,
                "tail": tail,
                "source_chunk_id": source_chunk_id,
                "confidence": confidence,
                "review_status": "candidate",
            }
        )

    for chunk in evidence_chunks:
        text = chunk["text"]
        chunk_id = chunk["chunk_id"]
        source_type = chunk["source_type"]

        entities = extract_entities_from_text(text)

        for entity in entities:
            entity_id = get_entity_id(entity["name"], entity["entity_type"])
            entity_map[(entity["name"], entity["entity_type"])]["source_chunk_ids"].append(chunk_id)

        entity_names = {entity["name"] for entity in entities}

        # Regulation / SOP relations
        if "疏散通道" in entity_names and any(k in text for k in ["畅通", "不得占用", "不得堵塞", "不应占用", "不应堵塞"]):
            add_triple("疏散通道", "requires_status", "畅通", chunk_id, "Facility", "Status", 0.75)

        if "安全出口" in entity_names and any(k in text for k in ["畅通", "不得上锁", "不得遮挡", "不得封闭", "锁闭"]):
            add_triple("安全出口", "requires_status", "畅通", chunk_id, "Facility", "Status", 0.75)

        if "消防车通道" in entity_names and any(k in text for k in ["畅通", "不得占用", "不得堵塞", "不准许"]):
            add_triple("消防车通道", "requires_status", "畅通", chunk_id, "Facility", "Status", 0.75)

        if "人员密集场所" in entity_names and any(k in text for k in ["疏散", "引导"]):
            add_triple("人员密集场所", "requires_action", "组织引导疏散", chunk_id, "LocationType", "Action", 0.72)

        if "火灾隐患" in entity_names and any(k in text for k in ["整改", "消除"]):
            add_triple("火灾隐患", "requires_action", "整改消除", chunk_id, "Hazard", "Action", 0.72)

        if "动火作业" in entity_names or "明火作业" in entity_names:
            if any(k in text for k in ["审批", "监护", "禁止", "不准许", "不得"]):
                add_triple("动火作业", "requires_action", "审批与现场监护", chunk_id, "Hazard", "Action", 0.70)

        if "消防控制室值班人员" in entity_names and any(k in text for k in ["火灾报警", "立即确认", "值班"]):
            add_triple("消防控制室值班人员", "has_responsibility", "确认火灾报警并联动处置", chunk_id, "Role", "Action", 0.68)

        if "消防演练" in entity_names and any(k in text for k in ["每半年", "每年", "至少"]):
            add_triple("消防演练", "requires_status", "定期开展", chunk_id, "Action", "Status", 0.70)

        if "消防安全培训" in entity_names and any(k in text for k in ["每半年", "每年", "培训"]):
            add_triple("消防安全培训", "requires_status", "定期开展", chunk_id, "Action", "Status", 0.70)

        if "CERT" in entity_names and any(k in text.lower() for k in ["evacuation", "response", "rescue", "assembly area"]):
            add_triple("CERT", "requires_action", "emergency response and evacuation support", chunk_id, "Role", "Action", 0.68)

        # Case relations
        if source_type == "case":
            case_title = chunk.get("title") or chunk.get("source_group") or chunk.get("source_id") or "事故案例"

            if "直接原因" in text:
                add_triple(case_title, "has_cause", "直接原因", chunk_id, "Case", "CaseSection", 0.65)

            if "间接原因" in text:
                add_triple(case_title, "has_cause", "间接原因", chunk_id, "Case", "CaseSection", 0.65)

            if "存在的主要问题" in text or "主要问题" in text or "暴露" in text:
                add_triple(case_title, "has_problem", "事故暴露问题", chunk_id, "Case", "Problem", 0.65)

            if "整改" in text or "防范措施" in text or "工作建议" in text:
                add_triple(case_title, "has_recommendation", "整改和防范措施", chunk_id, "Case", "Recommendation", 0.62)

            if "疏散通道" in entity_names or "安全出口" in entity_names or "防盗网" in entity_names or "广告牌" in entity_names:
                add_triple(case_title, "has_problem", "疏散逃生受阻", chunk_id, "Case", "Problem", 0.68)

            if "聚氨酯泡沫" in entity_names or "挤塑板" in entity_names or "易燃气体" in entity_names:
                add_triple(case_title, "has_cause", "可燃材料和易燃气体风险", chunk_id, "Case", "Hazard", 0.68)

    entities = list(entity_map.values())

    for entity in entities:
        entity["source_chunk_ids"] = sorted(set(entity["source_chunk_ids"]))

    return entities, list(relation_map.values()), triples


# =========================
# 4C mock tools
# =========================

def build_4c_mock_tools() -> None:
    sensor_demo = {
        "scenario_id": "mall_electrical_fire_demo",
        "location": "购物中心A-3F-电气间",
        "timestamp": "2026-06-24T12:00:00",
        "ttl_seconds": 60,
        "temperature_c": 78,
        "smoke_density": "high",
        "co_ppm": 120,
        "flame_detected": True,
        "power_status": "unknown",
    }

    building_layout_demo = {
        "building_id": "mall_a",
        "building_name": "购物中心A",
        "building_type": "large_commercial_complex",
        "floors": ["B1", "1F", "2F", "3F", "4F"],
        "incident_floor": "3F",
        "high_risk_areas": [
            {"floor": "3F", "area": "电气间", "risk": "electrical_fire"},
            {"floor": "3F", "area": "餐饮区", "risk": "gas_and_open_flame"},
            {"floor": "B1", "area": "仓储区", "risk": "combustible_storage"},
        ],
        "assembly_areas": ["北广场", "西侧停车场"],
    }

    route_status_demo = {
        "building_id": "mall_a",
        "floor": "3F",
        "blocked_routes": ["3F-East-Corridor"],
        "available_exits": ["3F-West-Staircase", "3F-North-Staircase"],
        "unknown_routes": ["3F-South-Service-Corridor"],
        "risk_note": "东侧通道被杂物堵塞，需优先确认替代疏散路线。",
    }

    resource_status_demo = {
        "incident_location": "购物中心A",
        "fire_units_available": 3,
        "medical_units_available": 2,
        "nearest_fire_station_eta_min": 7,
        "water_supply_status": "available",
        "communication_status": "normal",
    }

    equipment_status_demo = {
        "building_id": "mall_a",
        "scba_available": 12,
        "thermal_camera_available": 2,
        "fire_extinguishers_nearby": 8,
        "sprinkler_status": "unknown",
        "fire_alarm_status": "triggered",
        "fire_control_room_status": "staff_on_duty",
    }

    tool_registry = [
        {
            "tool_name": "get_sensor_status",
            "description": "查询指定位置的模拟传感器状态。",
            "input_fields": ["location"],
            "output_fields": [
                "temperature_c",
                "smoke_density",
                "co_ppm",
                "flame_detected",
                "timestamp",
                "ttl_seconds",
            ],
            "data_file": "sensor_demo.json",
        },
        {
            "tool_name": "get_route_status",
            "description": "查询建筑楼层通道、出口和堵塞状态。",
            "input_fields": ["building_id", "floor"],
            "output_fields": [
                "blocked_routes",
                "available_exits",
                "unknown_routes",
                "risk_note",
            ],
            "data_file": "route_status_demo.json",
        },
        {
            "tool_name": "get_resource_status",
            "description": "查询消防、医疗、水源和通信资源状态。",
            "input_fields": ["incident_location"],
            "output_fields": [
                "fire_units_available",
                "medical_units_available",
                "nearest_fire_station_eta_min",
                "water_supply_status",
                "communication_status",
            ],
            "data_file": "resource_status_demo.json",
        },
        {
            "tool_name": "get_equipment_status",
            "description": "查询消防装备和建筑消防系统状态。",
            "input_fields": ["building_id"],
            "output_fields": [
                "scba_available",
                "thermal_camera_available",
                "sprinkler_status",
                "fire_alarm_status",
                "fire_control_room_status",
            ],
            "data_file": "equipment_status_demo.json",
        },
    ]

    write_json(sensor_demo, OUT_4C / "sensor_demo.json")
    write_json(building_layout_demo, OUT_4C / "building_layout_demo.json")
    write_json(route_status_demo, OUT_4C / "route_status_demo.json")
    write_json(resource_status_demo, OUT_4C / "resource_status_demo.json")
    write_json(equipment_status_demo, OUT_4C / "equipment_status_demo.json")
    write_json(tool_registry, OUT_4C / "tool_registry.json")


# =========================
# Validation summary
# =========================

def build_processed_quality_report(
    evidence_chunks: list[dict[str, Any]],
    stable_rules: list[dict[str, Any]],
    safety_constraints: list[dict[str, Any]],
    sop_templates: list[dict[str, Any]],
    entities: list[dict[str, Any]],
    relations: list[dict[str, Any]],
    triples: list[dict[str, Any]],
) -> dict[str, Any]:
    unknown_chunks = [c for c in evidence_chunks if c["source_type"] == "unknown"]
    null_title_chunks = [c for c in evidence_chunks if not c.get("title")]

    long_rules = [
        r for r in stable_rules
        if len(r.get("rule_statement", "")) > 350
    ]

    return {
        "unknown_chunk_count": len(unknown_chunks),
        "unknown_chunk_examples": [
            {
                "chunk_id": c["chunk_id"],
                "source_id": c["source_id"],
                "text_preview": c["text"][:80],
            }
            for c in unknown_chunks[:10]
        ],
        "null_title_chunk_count": len(null_title_chunks),
        "long_rule_count_over_350_chars": len(long_rules),
        "long_rule_examples": [
            {
                "rule_id": r["rule_id"],
                "source_id": r["source_id"],
                "text_preview": r["rule_statement"][:120],
            }
            for r in long_rules[:10]
        ],
        "source_type_counts": dict(Counter(c["source_type"] for c in evidence_chunks)),
        "language_counts": dict(Counter(c["language"] for c in evidence_chunks)),
        "stable_rule_type_counts": dict(Counter(r["rule_type"] for r in stable_rules)),
        "safety_constraint_type_counts": dict(Counter(c["constraint_type"] for c in safety_constraints)),
        "entity_type_counts": dict(Counter(e["entity_type"] for e in entities)),
        "relation_counts": dict(Counter(t["relation"] for t in triples)),
    }


# =========================
# Main
# =========================

def main() -> None:
    if not CHUNKS_PATH.exists():
        raise FileNotFoundError(f"Missing chunks file: {CHUNKS_PATH}")

    raw_chunks = read_jsonl(CHUNKS_PATH)
    evidence_chunks = normalize_evidence_chunks(raw_chunks)

    stable_rules, safety_constraints, sop_templates = build_stable_rules(evidence_chunks)

    entities, relations, triples = build_candidate_kg(evidence_chunks)

    # 4B
    write_jsonl(evidence_chunks, OUT_4B / "evidence_chunks.jsonl")
    write_jsonl(entities, OUT_4B / "entities.jsonl")
    write_jsonl(relations, OUT_4B / "relations.jsonl")
    write_jsonl(triples, OUT_4B / "triples.jsonl")

    # 4A
    write_jsonl(stable_rules, OUT_4A / "stable_rules.jsonl")
    write_jsonl(safety_constraints, OUT_4A / "safety_constraints.jsonl")
    write_jsonl(sop_templates, OUT_4A / "sop_templates.jsonl")

    # 4C
    build_4c_mock_tools()

    quality_report = build_processed_quality_report(
        evidence_chunks=evidence_chunks,
        stable_rules=stable_rules,
        safety_constraints=safety_constraints,
        sop_templates=sop_templates,
        entities=entities,
        relations=relations,
        triples=triples,
    )

    metadata = {
        "version": "processed_v2",
        "generated_at": datetime.now().isoformat(),
        "input_chunks": str(CHUNKS_PATH),
        "evidence_chunk_count": len(evidence_chunks),
        "stable_rule_count": len(stable_rules),
        "safety_constraint_count": len(safety_constraints),
        "sop_template_count": len(sop_templates),
        "entity_count": len(entities),
        "relation_count": len(relations),
        "triple_count": len(triples),
        "source_type_counts": dict(Counter(c["source_type"] for c in evidence_chunks)),
        "language_counts": dict(Counter(c["language"] for c in evidence_chunks)),
        "note": (
            "Processed v2 generated from cleaned_chunks. "
            "Source types and titles are inferred from source_id. "
            "Stable rules are extracted as sentence-level candidates. "
            "Rules, constraints, SOP templates and KG triples still require human review."
        ),
    }

    write_json(metadata, OUT_4B / "kg_metadata.json")
    write_json(quality_report, OUT_4B / "processed_quality_report.json")

    print("Processed data generated successfully.")
    print(json.dumps(metadata, ensure_ascii=False, indent=2))
    print("\nProcessed quality report:")
    print(json.dumps(quality_report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
