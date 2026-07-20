"""Pure JSONL resource-record loading and identifier helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fire_agent_demo.shared.paths import PROCESSED_DATA_DIR


DEFAULT_RULE_DIR = PROCESSED_DATA_DIR / "4A_cag_rules"
DEFAULT_EVIDENCE_DIR = PROCESSED_DATA_DIR / "4B_fire_kg_graphrag"

RULE_FILES = {
    "stable_rule": "stable_rules.jsonl",
    "safety_constraint": "safety_constraints.jsonl",
    "sop_template": "sop_templates.jsonl",
}
EVIDENCE_FILE_CANDIDATES = (
    "evidence_chunks.jsonl",
    "chunks.jsonl",
    "kg_evidence_chunks.jsonl",
)
TRIPLE_FILE_CANDIDATES = ("triples.jsonl", "kg_triples.jsonl")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def get_record_text(record: dict[str, Any]) -> str:
    for key in (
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
    ):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def get_record_id(
    record: dict[str, Any],
    fallback_prefix: str,
    index: int,
) -> str:
    for key in ("rule_id", "constraint_id", "template_id", "id"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return f"{fallback_prefix.upper()}_{index:04d}"


def load_rule_records(
    rule_dir: Path = DEFAULT_RULE_DIR,
) -> list[dict[str, Any]]:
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


def inspect_jsonl_candidate(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"path": path, "usable": False, "reason": "missing", "record_count": 0}
    if not path.is_file():
        return {
            "path": path,
            "usable": False,
            "reason": "not_a_file",
            "record_count": 0,
        }
    if path.stat().st_size == 0:
        return {
            "path": path,
            "usable": False,
            "reason": "empty_file",
            "record_count": 0,
        }
    count = 0
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line_number, raw_line in enumerate(handle, start=1):
                line = raw_line.strip()
                if not line:
                    continue
                payload = json.loads(line)
                if not isinstance(payload, dict):
                    return {
                        "path": path,
                        "usable": False,
                        "reason": f"record_not_object:{line_number}",
                        "record_count": count,
                    }
                count += 1
    except UnicodeDecodeError as exc:
        return {
            "path": path,
            "usable": False,
            "reason": f"utf8_error:{exc.start}",
            "record_count": count,
        }
    except json.JSONDecodeError as exc:
        return {
            "path": path,
            "usable": False,
            "reason": f"json_error:{exc.lineno}:{exc.msg}",
            "record_count": count,
        }
    if count == 0:
        return {
            "path": path,
            "usable": False,
            "reason": "no_records",
            "record_count": 0,
        }
    return {"path": path, "usable": True, "reason": "ok", "record_count": count}


def select_usable_jsonl_candidate(
    directory: Path,
    candidates: tuple[str, ...],
) -> tuple[Path | None, list[dict[str, Any]]]:
    diagnostics: list[dict[str, Any]] = []
    for filename in candidates:
        path = directory / filename
        result = inspect_jsonl_candidate(path)
        if result["usable"]:
            return path, diagnostics
        diagnostics.append(
            {
                "candidate": filename,
                "path": path.as_posix(),
                "reason": result["reason"],
                "record_count": result["record_count"],
            }
        )
    return None, diagnostics


def find_first_usable_jsonl_file(
    directory: Path,
    candidates: tuple[str, ...],
) -> Path | None:
    selected, _ = select_usable_jsonl_candidate(directory, candidates)
    return selected


def find_evidence_file(evidence_dir: Path) -> Path | None:
    return find_first_usable_jsonl_file(evidence_dir, EVIDENCE_FILE_CANDIDATES)


def find_triple_file(evidence_dir: Path) -> Path | None:
    return find_first_usable_jsonl_file(evidence_dir, TRIPLE_FILE_CANDIDATES)


def get_chunk_id(record: dict[str, Any]) -> str:
    for key in ("chunk_id", "evidence_id", "id", "source_chunk_id"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "UNKNOWN_CHUNK"


def get_chunk_text(record: dict[str, Any]) -> str:
    for key in (
        "text",
        "chunk_text",
        "clean_text",
        "content",
        "evidence_text",
        "evidence_quote",
        "summary",
        "sentence",
        "original_text",
    ):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def get_search_text(record: dict[str, Any]) -> str:
    parts: list[str] = []
    for key in ("title", "source_id", "source_group", "source_type", "language"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value.strip())
    text = get_chunk_text(record)
    if text:
        parts.append(text)
    return " ".join(parts).strip()


def load_evidence_chunks(
    evidence_dir: str | Path = DEFAULT_EVIDENCE_DIR,
    *,
    source_file: str | Path | None = None,
) -> list[dict[str, Any]]:
    directory = Path(evidence_dir)
    evidence_file = (
        Path(source_file)
        if source_file is not None
        else find_evidence_file(directory)
    )
    if evidence_file is None:
        return []
    loaded: list[dict[str, Any]] = []
    for record in read_jsonl(evidence_file):
        chunk_text = get_chunk_text(record)
        search_text = get_search_text(record)
        if not chunk_text and not search_text:
            continue
        item = dict(record)
        item["_chunk_id"] = get_chunk_id(record)
        item["_chunk_text"] = chunk_text
        item["_search_text"] = search_text
        item["_source_file"] = evidence_file.name
        loaded.append(item)
    return loaded


def stringify_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, dict):
        parts = [
            str(value[key]).strip()
            for key in (
                "name",
                "label",
                "text",
                "value",
                "id",
                "type",
                "entity",
                "entity_name",
            )
            if isinstance(value.get(key), str) and str(value[key]).strip()
        ]
        return " ".join(parts).strip()
    if isinstance(value, list):
        return " ".join(
            part for part in (stringify_value(item) for item in value) if part
        ).strip()
    return str(value).strip()


def get_triple_id(record: dict[str, Any]) -> str:
    for key in ("triple_id", "id", "kg_triple_id"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return "UNKNOWN_TRIPLE"


def get_triple_text(record: dict[str, Any]) -> str:
    parts = [
        stringify_value(record.get(key))
        for key in (
            "subject",
            "subject_name",
            "head",
            "head_entity",
            "source_entity",
            "predicate",
            "relation",
            "relation_type",
            "edge",
            "object",
            "object_name",
            "tail",
            "tail_entity",
            "target_entity",
            "statement",
            "triple_text",
            "evidence_quote",
            "text",
            "description",
            "title",
        )
    ]
    return " ".join(part for part in parts if part).strip()


def get_triple_chunk_ids(record: dict[str, Any]) -> list[str]:
    chunk_ids: set[str] = set()
    for key in (
        "source_chunk_id",
        "chunk_id",
        "evidence_chunk_id",
        "evidence_id",
        "supporting_chunk_id",
    ):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            chunk_ids.add(value.strip())
        elif isinstance(value, list):
            for item in value:
                item_text = stringify_value(item)
                if item_text:
                    chunk_ids.add(item_text)
    for key in (
        "source_chunks",
        "evidence_chunks",
        "supporting_chunks",
        "evidence",
    ):
        value = record.get(key)
        if not isinstance(value, list):
            continue
        for item in value:
            if isinstance(item, dict):
                for chunk_key in ("chunk_id", "source_chunk_id", "id"):
                    chunk_value = item.get(chunk_key)
                    if isinstance(chunk_value, str) and chunk_value.strip():
                        chunk_ids.add(chunk_value.strip())
            elif isinstance(item, str) and item.strip():
                chunk_ids.add(item.strip())
    return sorted(chunk_ids)


def load_kg_triples(
    evidence_dir: str | Path = DEFAULT_EVIDENCE_DIR,
    *,
    source_file: str | Path | None = None,
) -> list[dict[str, Any]]:
    directory = Path(evidence_dir)
    triple_file = (
        Path(source_file) if source_file is not None else find_triple_file(directory)
    )
    if triple_file is None:
        return []
    loaded: list[dict[str, Any]] = []
    for record in read_jsonl(triple_file):
        triple_text = get_triple_text(record)
        if not triple_text:
            continue
        item = dict(record)
        item["_triple_id"] = get_triple_id(record)
        item["_triple_text"] = triple_text
        item["_linked_chunk_ids"] = get_triple_chunk_ids(record)
        item["_source_file"] = triple_file.name
        loaded.append(item)
    return loaded


__all__ = [
    "DEFAULT_EVIDENCE_DIR",
    "DEFAULT_RULE_DIR",
    "EVIDENCE_FILE_CANDIDATES",
    "RULE_FILES",
    "TRIPLE_FILE_CANDIDATES",
    "find_evidence_file",
    "find_first_usable_jsonl_file",
    "find_triple_file",
    "get_chunk_id",
    "get_chunk_text",
    "get_record_id",
    "get_record_text",
    "get_search_text",
    "get_triple_chunk_ids",
    "get_triple_id",
    "get_triple_text",
    "inspect_jsonl_candidate",
    "load_evidence_chunks",
    "load_kg_triples",
    "load_rule_records",
    "read_jsonl",
    "select_usable_jsonl_candidate",
    "stringify_value",
]
