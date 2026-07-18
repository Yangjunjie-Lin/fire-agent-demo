"""Deterministically extract candidate Fire-KG entities and triples from chunks.

The extraction vocabulary is an offline JSON resource.  The same chunks and
rules therefore produce byte-for-byte identical entity, relation, and triple
JSONL files.  Promotion to ``data/processed`` requires an explicit, recorded
human-approval context.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.shared.paths import REPO_ROOT

DEFAULT_RULES_PATH = REPO_ROOT / "data" / "sources" / "kg_extraction_rules.json"
DEFAULT_CHUNKS_PATH = (
    REPO_ROOT / "data" / "interim" / "cleaned_chunks" / "chunks.jsonl"
)
DEFAULT_INTERIM_KG_DIR = REPO_ROOT / "data" / "interim" / "kg_rebuild"
DEFAULT_PROCESSED_KG_DIR = (
    REPO_ROOT / "data" / "processed" / "4B_fire_kg_graphrag"
)
EXTRACTOR_VERSION = "deterministic_chunk_kg_v1"


class KGRebuildError(RuntimeError):
    """Raised when candidate extraction or approved promotion is invalid."""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _stable_id(prefix: str, *parts: str) -> str:
    normalized = "|".join(str(part).strip() for part in parts)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:20].upper()
    return f"{prefix}_{digest}"


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _file_sha256(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def read_jsonl(path: Path | str) -> list[dict[str, Any]]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Missing chunks file: {path}")

    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise KGRebuildError(
                    f"Invalid JSONL at {path}, line {line_number}"
                ) from exc
            if not isinstance(value, dict):
                raise KGRebuildError(
                    f"Expected a JSON object at {path}, line {line_number}"
                )
            records.append(value)
    return records


def _load_rules(path: Path | str) -> dict[str, Any]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Missing KG extraction rules: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise KGRebuildError("KG extraction rules must be a JSON object")
    if not isinstance(payload.get("entities"), list):
        raise KGRebuildError("KG extraction rules require an entities list")
    if not isinstance(payload.get("triple_rules"), list):
        raise KGRebuildError("KG extraction rules require a triple_rules list")
    return payload


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def _jsonl_bytes(records: Iterable[dict[str, Any]]) -> bytes:
    lines = [
        json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        for record in records
    ]
    return (("\n".join(lines) + "\n") if lines else "").encode("utf-8")


def _json_bytes(payload: dict[str, Any]) -> bytes:
    return (
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")


def _chunk_text(chunk: dict[str, Any]) -> str:
    for field in ("text", "content", "chunk_text", "clean_text"):
        value = chunk.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _infer_source_type(chunk: dict[str, Any]) -> str:
    explicit = str(
        chunk.get("source_type")
        or chunk.get("category")
        or chunk.get("doc_type")
        or ""
    ).lower()
    source_id = str(chunk.get("source_id") or "").lower()
    title = str(chunk.get("title") or chunk.get("source_title") or "").lower()
    combined = f"{source_id} {title} {explicit}"
    if source_id.startswith("src_case") or "事故" in combined or "调查报告" in combined:
        return "case"
    if (
        source_id.startswith("src_reg")
        or source_id.startswith("scdf_fire_code")
        or "消防法" in combined
        or "fire code" in combined
    ):
        return "regulation"
    if (
        source_id.startswith("scdf_cert")
        or source_id.startswith("scdf_emergency_response_plan")
        or any(token in combined for token in ("sop", "emergency response plan", "预案"))
    ):
        return "sop"
    return explicit or "unknown"


def _source_title(chunk: dict[str, Any], rules: dict[str, Any]) -> str:
    explicit = (
        chunk.get("title")
        or chunk.get("source_title")
        or chunk.get("document_title")
    )
    if explicit:
        return str(explicit)
    source_id = str(chunk.get("source_id") or "")
    for prefix, title in dict(rules.get("source_titles") or {}).items():
        if source_id.startswith(str(prefix)):
            return str(title)
    return source_id or "Unknown Document"


def normalize_chunks(
    raw_chunks: list[dict[str, Any]],
    rules: dict[str, Any],
) -> list[dict[str, Any]]:
    """Validate and normalize chunk fields used by the extractor."""

    normalized: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for index, chunk in enumerate(raw_chunks, start=1):
        text = _chunk_text(chunk)
        quality = str(chunk.get("quality_status") or "ready")
        if not text or quality not in {"ready", "review"}:
            continue
        chunk_id = str(chunk.get("chunk_id") or "").strip()
        if not chunk_id:
            content_hash = _sha256_bytes(text.encode("utf-8"))
            chunk_id = _stable_id(
                "CHK",
                str(chunk.get("source_id") or "unknown"),
                str(chunk.get("page_start") or index),
                content_hash,
            )
        if chunk_id in seen_ids:
            raise KGRebuildError(f"Duplicate chunk_id: {chunk_id}")
        seen_ids.add(chunk_id)
        normalized.append(
            {
                **chunk,
                "chunk_id": chunk_id,
                "text": text,
                "source_id": str(chunk.get("source_id") or "unknown"),
                "source_type": _infer_source_type(chunk),
                "title": _source_title(chunk, rules),
                "quality_status": quality,
            }
        )
    return sorted(normalized, key=lambda item: item["chunk_id"])


def _contains(text: str, value: str) -> bool:
    return value.casefold() in text.casefold()


def _matches_keywords(text: str, rule: dict[str, Any]) -> bool:
    keywords_any = [str(item) for item in rule.get("keywords_any") or []]
    keywords_all = [str(item) for item in rule.get("keywords_all") or []]
    if keywords_any and not any(_contains(text, item) for item in keywords_any):
        return False
    return all(_contains(text, item) for item in keywords_all)


def _matches_entities(
    entity_names: set[str],
    rule: dict[str, Any],
) -> bool:
    required_any = {str(item) for item in rule.get("entities_any") or []}
    required_all = {str(item) for item in rule.get("entities_all") or []}
    if required_any and not (required_any & entity_names):
        return False
    return required_all.issubset(entity_names)


def extract_candidate_kg(
    chunks: list[dict[str, Any]],
    rules: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return deterministic, evidence-linked entity/relation/triple records."""

    entity_specs = []
    for item in rules.get("entities") or []:
        if not isinstance(item, dict) or not item.get("name") or not item.get("entity_type"):
            raise KGRebuildError("Each entity rule requires name and entity_type")
        aliases = sorted(
            {
                str(alias)
                for alias in [item["name"], *(item.get("aliases") or [])]
                if str(alias).strip()
            },
            key=lambda value: (-len(value), value.casefold()),
        )
        entity_specs.append(
            {
                "name": str(item["name"]),
                "entity_type": str(item["entity_type"]),
                "aliases": aliases,
            }
        )
    entity_specs.sort(key=lambda item: (item["entity_type"], item["name"]))

    relation_descriptions = dict(rules.get("relation_descriptions") or {})
    entities_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    relations_by_name: dict[str, dict[str, Any]] = {}
    triples_by_key: dict[tuple[str, str, str, str], dict[str, Any]] = {}

    def ensure_entity(
        name: str,
        entity_type: str,
        *,
        aliases: Iterable[str] = (),
        chunk_id: str | None = None,
    ) -> dict[str, Any]:
        key = (entity_type, name)
        record = entities_by_key.get(key)
        if record is None:
            record = {
                "entity_id": _stable_id("ENT", entity_type, name),
                "name": name,
                "entity_type": entity_type,
                "aliases": sorted(set(aliases) - {name}),
                "source_chunk_ids": [],
                "review_status": "candidate",
                "generated_by": EXTRACTOR_VERSION,
            }
            entities_by_key[key] = record
        if chunk_id and chunk_id not in record["source_chunk_ids"]:
            record["source_chunk_ids"].append(chunk_id)
        return record

    def ensure_relation(name: str) -> dict[str, Any]:
        record = relations_by_name.get(name)
        if record is None:
            record = {
                "relation_id": _stable_id("REL", name),
                "name": name,
                "description": str(relation_descriptions.get(name) or ""),
                "generated_by": EXTRACTOR_VERSION,
            }
            relations_by_name[name] = record
        return record

    for chunk in chunks:
        text = chunk["text"]
        chunk_id = chunk["chunk_id"]
        entity_names: set[str] = set()
        for spec in entity_specs:
            matched_aliases = [
                alias for alias in spec["aliases"] if _contains(text, alias)
            ]
            if not matched_aliases:
                continue
            entity_names.add(spec["name"])
            ensure_entity(
                spec["name"],
                spec["entity_type"],
                aliases=spec["aliases"],
                chunk_id=chunk_id,
            )

        for rule in rules.get("triple_rules") or []:
            if not isinstance(rule, dict):
                raise KGRebuildError("Each triple rule must be a JSON object")
            source_types = {str(item) for item in rule.get("source_types") or []}
            if source_types and chunk["source_type"] not in source_types:
                continue
            if not _matches_entities(entity_names, rule):
                continue
            if not _matches_keywords(text, rule):
                continue

            head = (
                chunk["title"]
                if rule.get("head") == "$document_title"
                else str(rule.get("head") or "")
            )
            tail = str(rule.get("tail") or "")
            relation_name = str(rule.get("relation") or "")
            head_type = str(rule.get("head_type") or "Concept")
            tail_type = str(rule.get("tail_type") or "Concept")
            if not head or not tail or not relation_name:
                raise KGRebuildError(
                    "Each matching triple rule requires head, relation, and tail"
                )

            head_record = ensure_entity(head, head_type, chunk_id=chunk_id)
            tail_record = ensure_entity(tail, tail_type, chunk_id=chunk_id)
            relation_record = ensure_relation(relation_name)
            triple_key = (
                head_record["entity_id"],
                relation_record["relation_id"],
                tail_record["entity_id"],
                chunk_id,
            )
            if triple_key in triples_by_key:
                continue
            confidence = round(
                max(0.0, min(float(rule.get("confidence", 0.65)), 1.0)), 3
            )
            triples_by_key[triple_key] = {
                "triple_id": _stable_id("TRIPLE", *triple_key),
                "head_entity_id": head_record["entity_id"],
                "relation_id": relation_record["relation_id"],
                "tail_entity_id": tail_record["entity_id"],
                "head": head,
                "relation": relation_name,
                "tail": tail,
                "source_chunk_id": chunk_id,
                "source_id": chunk.get("source_id"),
                "evidence_quote": text[:260],
                "confidence": confidence,
                "review_status": "candidate",
                "generated_by": EXTRACTOR_VERSION,
            }

    entities = sorted(entities_by_key.values(), key=lambda item: item["entity_id"])
    for entity in entities:
        entity["source_chunk_ids"] = sorted(entity["source_chunk_ids"])
    relations = sorted(
        relations_by_name.values(), key=lambda item: item["relation_id"]
    )
    triples = sorted(triples_by_key.values(), key=lambda item: item["triple_id"])
    return entities, relations, triples


def _write_asset_set(
    output_dir: Path,
    *,
    entities: list[dict[str, Any]],
    relations: list[dict[str, Any]],
    triples: list[dict[str, Any]],
) -> dict[str, str]:
    payloads = {
        "entities.jsonl": _jsonl_bytes(entities),
        "relations.jsonl": _jsonl_bytes(relations),
        "triples.jsonl": _jsonl_bytes(triples),
    }
    hashes: dict[str, str] = {}
    for filename, payload in payloads.items():
        _atomic_write(output_dir / filename, payload)
        hashes[filename] = _sha256_bytes(payload)
    return hashes


def rebuild_kg_from_chunks(
    *,
    chunks_path: Path | str = DEFAULT_CHUNKS_PATH,
    rules_path: Path | str = DEFAULT_RULES_PATH,
    interim_dir: Path | str = DEFAULT_INTERIM_KG_DIR,
    processed_dir: Path | str = DEFAULT_PROCESSED_KG_DIR,
    promote: bool = False,
    approval_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Extract KG candidates into interim and optionally promote after approval."""

    chunks_path = Path(chunks_path)
    rules_path = Path(rules_path)
    interim_dir = Path(interim_dir)
    processed_dir = Path(processed_dir)

    if promote and not (
        isinstance(approval_context, dict)
        and approval_context.get("approved") is True
        and approval_context.get("reviewer")
    ):
        raise KGRebuildError(
            "KG promotion requires approval_context with approved=true and reviewer"
        )

    rules = _load_rules(rules_path)
    chunks = normalize_chunks(read_jsonl(chunks_path), rules)
    entities, relations, triples = extract_candidate_kg(chunks, rules)
    interim_hashes = _write_asset_set(
        interim_dir,
        entities=entities,
        relations=relations,
        triples=triples,
    )

    input_hash = _file_sha256(chunks_path)
    rules_hash = _file_sha256(rules_path)
    rebuild_id = _stable_id(
        "KGR", EXTRACTOR_VERSION, input_hash, rules_hash
    )
    promoted_hashes: dict[str, str] = {}
    if promote:
        promoted_hashes = _write_asset_set(
            processed_dir,
            entities=entities,
            relations=relations,
            triples=triples,
        )

    quality_report = {
        "stage": "deterministic_kg_quality_report_v1",
        "rebuild_id": rebuild_id,
        "input_chunk_count": len(chunks),
        "entity_count": len(entities),
        "relation_count": len(relations),
        "triple_count": len(triples),
        "triples_with_missing_chunk": 0,
        "entity_type_counts": dict(
            sorted(Counter(item["entity_type"] for item in entities).items())
        ),
        "relation_counts": dict(
            sorted(Counter(item["relation"] for item in triples).items())
        ),
    }
    metadata = {
        "stage": "deterministic_chunk_kg_rebuild_v1",
        "extractor_version": EXTRACTOR_VERSION,
        "rebuild_id": rebuild_id,
        "generated_at": utc_now_iso(),
        "input_chunks": str(chunks_path),
        "input_chunks_sha256": input_hash,
        "rules_path": str(rules_path),
        "rules_sha256": rules_hash,
        "entity_count": len(entities),
        "relation_count": len(relations),
        "triple_count": len(triples),
        "review_status": "candidate",
        "promoted_after_human_approval": promote,
        "approval_context": approval_context if promote else None,
        "asset_sha256": promoted_hashes or interim_hashes,
    }
    _atomic_write(interim_dir / "kg_metadata.json", _json_bytes(metadata))
    _atomic_write(
        interim_dir / "processed_quality_report.json",
        _json_bytes(quality_report),
    )
    if promote:
        _atomic_write(processed_dir / "kg_metadata.json", _json_bytes(metadata))
        _atomic_write(
            processed_dir / "processed_quality_report.json",
            _json_bytes(quality_report),
        )

    manifest = {
        **metadata,
        "interim_dir": str(interim_dir),
        "processed_dir": str(processed_dir) if promote else None,
        "interim_asset_sha256": interim_hashes,
        "processed_asset_sha256": promoted_hashes,
        "processed_assets_modified": promote,
        "reproducibility": {
            "stable_ids": True,
            "sorted_records": True,
            "atomic_file_replace": True,
            "same_input_and_rules_produce_same_jsonl": True,
        },
    }
    _atomic_write(interim_dir / "rebuild_manifest.json", _json_bytes(manifest))
    return manifest
