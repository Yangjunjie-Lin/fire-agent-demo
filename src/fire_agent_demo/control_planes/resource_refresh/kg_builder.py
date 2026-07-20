"""Build a conservative, evidence-backed starter graph from cleaned chunks.

The builder records document-to-concept ``CITES`` edges only.  It deliberately
does not invent causal or operational relations; richer relations remain
``candidate`` data for a later extraction-and-review stage.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class Concept:
    entity_type: str
    canonical_name: str
    aliases: tuple[str, ...]


CONCEPTS = (
    Concept("FIRE", "火灾", ("火灾", "火情", "fire")),
    Concept("SMOKE", "烟气", ("烟气", "浓烟", "烟雾", "smoke")),
    Concept("PERSON", "被困人员", ("被困人员", "人员被困", "失联人员", "trapped person", "trapped occupant")),
    Concept("PASSAGE", "疏散通道", ("疏散通道", "疏散路线", "evacuation route", "escape route")),
    Concept("PASSAGE", "安全出口", ("安全出口", "emergency exit", "exit access")),
    Concept("EQUIPMENT", "灭火器", ("灭火器", "fire extinguisher")),
    Concept("EQUIPMENT", "自动喷水灭火系统", ("自动喷水灭火系统", "自动喷水", "sprinkler system")),
    Concept("EQUIPMENT", "消火栓", ("消火栓", "fire hydrant")),
    Concept("ACTION", "疏散", ("疏散", "evacuation", "evacuate")),
    Concept("ACTION", "搜救", ("搜救", "search and rescue")),
    Concept("ACTION", "灭火", ("灭火", "firefighting", "fire-fighting")),
    Concept("HAZARD", "易燃易爆物", ("易燃易爆", "易燃物", "flammable material", "explosive material")),
    Concept("HAZARD", "燃气", ("燃气", "可燃气体", "flammable gas")),
    Concept("RESOURCE", "消防救援队伍", ("消防救援队伍", "消防队", "fire brigade")),
    Concept("LOCATION", "防火分区", ("防火分区", "fire compartment")),
)

BUILDER_NAME = "starter_kg_v1"


def _identifier(prefix: str, *parts: str) -> str:
    digest = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16].upper()
    return f"{prefix}_{digest}"


def _find_alias(text: str, aliases: tuple[str, ...]) -> tuple[str, int] | None:
    lowered = text.lower()
    for alias in aliases:
        target = alias.lower()
        if re.fullmatch(r"[a-z -]+", target):
            match = re.search(rf"\b{re.escape(target)}\b", lowered)
            if match:
                return alias, match.start()
        else:
            index = lowered.find(target)
            if index >= 0:
                return alias, index
    return None


def build_candidate_kg(connection: sqlite3.Connection) -> dict[str, int]:
    """Replace generated candidate KG records and return generated counts."""

    sources = list(
        connection.execute(
            "SELECT source_id, title, category FROM sources WHERE extraction_status = 'ready'"
        )
    )
    chunks_by_source: dict[str, list[sqlite3.Row]] = {}
    for row in connection.execute(
        "SELECT chunk_id, source_id, page_start, text FROM chunks ORDER BY source_id, page_start"
    ):
        chunks_by_source.setdefault(row["source_id"], []).append(row)

    entities: dict[str, tuple[str, str, str, str, str]] = {}
    relations: dict[str, tuple[str, str, str, str, float, str, None, None, str]] = {}
    evidence: dict[str, tuple[str, str, str | None, str | None, str, int, str, float]] = {}

    for source in sources:
        source_chunks = chunks_by_source.get(source["source_id"], [])
        if not source_chunks:
            continue
        source_type = "CASE" if source["category"] == "case" else "RULE"
        source_entity_id = _identifier("ENT", source_type, source["source_id"])
        entities[source_entity_id] = (
            source_entity_id,
            source_type,
            source["title"],
            "[]",
            json.dumps({"source_id": source["source_id"], "builder": BUILDER_NAME}, ensure_ascii=False),
        )
        first_chunk = source_chunks[0]
        evidence_id = _identifier("EVD", source_entity_id, first_chunk["chunk_id"])
        evidence[evidence_id] = (
            evidence_id,
            first_chunk["chunk_id"],
            source_entity_id,
            None,
            first_chunk["text"][:240],
            first_chunk["page_start"],
            "deterministic_document_link",
            1.0,
        )

        for concept in CONCEPTS:
            for chunk in source_chunks:
                match = _find_alias(chunk["text"], concept.aliases)
                if not match:
                    continue
                alias, position = match
                concept_id = _identifier("ENT", concept.entity_type, concept.canonical_name)
                entities[concept_id] = (
                    concept_id,
                    concept.entity_type,
                    concept.canonical_name,
                    json.dumps(concept.aliases, ensure_ascii=False),
                    json.dumps({"builder": BUILDER_NAME}),
                )
                relation_id = _identifier("REL", source_entity_id, "CITES", concept_id)
                relations[relation_id] = (
                    relation_id,
                    source_entity_id,
                    "CITES",
                    concept_id,
                    1.0,
                    "candidate",
                    None,
                    None,
                    json.dumps({"matched_alias": alias, "builder": BUILDER_NAME}, ensure_ascii=False),
                )
                start = max(0, position - 100)
                end = min(len(chunk["text"]), position + len(alias) + 140)
                relation_evidence_id = _identifier("EVD", relation_id, chunk["chunk_id"])
                evidence[relation_evidence_id] = (
                    relation_evidence_id,
                    chunk["chunk_id"],
                    None,
                    relation_id,
                    chunk["text"][start:end],
                    chunk["page_start"],
                    "controlled_vocabulary_match",
                    1.0,
                )
                break

    with connection:
        # Only replace records owned by this deterministic builder. Manually
        # validated or externally imported graph records must survive rebuilds.
        connection.execute(
            """DELETE FROM evidence_links
               WHERE relation_id IN (
                   SELECT relation_id FROM relations
                   WHERE json_extract(attributes_json, '$.builder') = ?
               ) OR entity_id IN (
                   SELECT entity_id FROM entities
                   WHERE json_extract(attributes_json, '$.builder') = ?
               )""",
            (BUILDER_NAME, BUILDER_NAME),
        )
        connection.execute(
            "DELETE FROM relations WHERE json_extract(attributes_json, '$.builder') = ?",
            (BUILDER_NAME,),
        )
        connection.execute(
            "DELETE FROM entities WHERE json_extract(attributes_json, '$.builder') = ?",
            (BUILDER_NAME,),
        )
        connection.executemany(
            "INSERT INTO entities(entity_id, entity_type, canonical_name, aliases_json, attributes_json, status) VALUES (?, ?, ?, ?, ?, 'candidate')",
            entities.values(),
        )
        connection.executemany("INSERT INTO relations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", relations.values())
        connection.executemany("INSERT INTO evidence_links VALUES (?, ?, ?, ?, ?, ?, ?, ?)", evidence.values())

    return {"entities": len(entities), "relations": len(relations), "evidence_links": len(evidence)}
