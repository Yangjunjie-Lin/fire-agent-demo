"""Resource Bundle schema and Normative Rule / Knowledge-Evidence / Operational State validation."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from fire_agent_demo.shared.resources.records import (
    get_chunk_id,
    get_chunk_text,
    get_record_id,
    get_record_text,
    get_triple_chunk_ids,
    get_triple_id,
    get_triple_text,
)
from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.shared.resources.models import (
    LoadedResourceBundle,
    ResourceBundleConfig,
)

APPROVED_STATUSES = frozenset(
    {"approved", "adjudicated", "verified", "reviewed", "accepted"}
)
UNREVIEWED_STATUSES = frozenset(
    {"candidate", "unreviewed", "draft", "pending", "unknown", "missing"}
)
REVIEW_COUNT_KEYS = (
    "approved",
    "adjudicated",
    "verified",
    "reviewed",
    "candidate",
    "missing",
    "other",
)
ISO_TIMESTAMP_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?)?$"
)

SCHEMA_PATH = (
    PROJECT_ROOT / "schemas" / "resource_bundle_v1" / "resource_bundle.schema.json"
)


def _load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_against_schema(payload: dict[str, Any]) -> None:
    try:
        Draft202012Validator(_load_schema()).validate(payload)
    except ValidationError as exc:
        location = ".".join(str(item) for item in exc.absolute_path)
        prefix = f"resource_bundle.{location}" if location else "resource_bundle"
        raise ValueError(f"{prefix}: {exc.message}") from exc


def _record_review_status(record: dict[str, Any]) -> str | None:
    for key in ("review_status", "approval_status"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().lower()
    return None


def is_unreviewed_record(record: dict[str, Any]) -> bool:
    status = _record_review_status(record)
    if status is None:
        return True  # missing = unreviewed
    if status in APPROVED_STATUSES:
        return False
    return True


def empty_review_counts() -> dict[str, int]:
    return {key: 0 for key in REVIEW_COUNT_KEYS}


def compute_review_counts(records: list[dict[str, Any]]) -> dict[str, int]:
    counts = empty_review_counts()
    for record in records:
        status = _record_review_status(record)
        if status is None:
            counts["missing"] += 1
        elif status == "accepted":
            # Fold into approved bucket; parent count schema has no accepted key.
            counts["approved"] += 1
        elif status in ("approved", "adjudicated", "verified", "reviewed", "candidate"):
            counts[status] += 1
        elif status == "missing":
            counts["missing"] += 1
        else:
            counts["other"] += 1
    return counts


def merge_review_counts(*count_maps: dict[str, int]) -> dict[str, int]:
    merged = empty_review_counts()
    for counts in count_maps:
        for key in REVIEW_COUNT_KEYS:
            merged[key] += int(counts.get(key) or 0)
    return merged


def actual_review_status_from_counts(counts: dict[str, int]) -> str:
    total = sum(int(counts.get(key) or 0) for key in REVIEW_COUNT_KEYS)
    if total == 0:
        return "empty"
    approved = sum(
        int(counts.get(key) or 0)
        for key in ("approved", "adjudicated", "verified", "reviewed")
    )
    unreviewed = (
        int(counts.get("candidate") or 0)
        + int(counts.get("missing") or 0)
        + int(counts.get("other") or 0)
    )
    if unreviewed == 0:
        return "approved_only"
    elif approved == 0:
        return "unreviewed"
    return "mixed"


def review_status_from_counts(
    counts: dict[str, int],
    *,
    allow_unreviewed_assets: bool | None = None,
) -> str:
    """Compatibility alias for the actual review status.

    The review policy is reported separately by manifests, so
    allow_unreviewed_assets no longer changes the status label.
    """

    return actual_review_status_from_counts(counts)


def formal_resource_eligible(
    *,
    allow_unreviewed_assets: bool,
    records: list[dict[str, Any]],
    require_triples: bool = False,
    actual_review_status: str | None = None,
    required_layers_valid: bool = True,
) -> bool:
    if allow_unreviewed_assets:
        return False
    if not require_triples:
        return False
    if actual_review_status is not None and actual_review_status != "approved_only":
        return False
    if not required_layers_valid:
        return False
    for record in records:
        status = _record_review_status(record)
        if status is None or status not in APPROVED_STATUSES:
            return False
    return True


def _duplicate_ids(ids: list[str]) -> list[str]:
    seen: set[str] = set()
    duplicates: list[str] = []
    for item in ids:
        if item in seen and item not in duplicates:
            duplicates.append(item)
        seen.add(item)
    return duplicates


def validate_rule_layer(
    *,
    config: ResourceBundleConfig,
    rule_directory: Path,
    rule_records: list[dict[str, Any]],
    rule_files: list[Path],
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    if not config.rule_layer.enabled:
        return {"errors": errors, "warnings": warnings, "duplicate_ids": []}

    if not rule_directory.is_dir():
        errors.append(f"Normative Rule Context rule directory missing: {rule_directory.as_posix()}")
        return {"errors": errors, "warnings": warnings, "duplicate_ids": []}

    existing = [path for path in rule_files if path.is_file()]
    if not existing:
        errors.append(
            "Normative Rule Context rule layer enabled but no rule files found "
            f"under {rule_directory.as_posix()}"
        )
    if not rule_records:
        errors.append("Normative Rule Context rule layer enabled but no valid rule records were loaded")

    for path in existing:
        try:
            for line_no, line in enumerate(
                path.read_text(encoding="utf-8").splitlines(), start=1
            ):
                if not line.strip():
                    continue
                json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"Normative Rule Context JSONL parse error in {path.name}:{line_no}: {exc.msg}")

    empty_text_ids: list[str] = []
    record_ids: list[str] = []
    unreviewed_ids: list[str] = []

    for index, record in enumerate(rule_records, start=1):
        record_id = str(
            record.get("_record_id")
            or get_record_id(record, str(record.get("_record_kind") or "rule"), index)
        )
        record_ids.append(record_id)
        text = str(record.get("_record_text") or get_record_text(record) or "").strip()
        if not text:
            empty_text_ids.append(record_id)
        if is_unreviewed_record(record):
            unreviewed_ids.append(record_id)

    duplicates = _duplicate_ids(record_ids)
    if duplicates:
        errors.append(f"Normative Rule Context duplicate rule IDs: {duplicates[:20]}")
    if empty_text_ids:
        errors.append(f"Normative Rule Context records with empty text: {empty_text_ids[:20]}")
    if unreviewed_ids and not config.safety.allow_unreviewed_assets:
        errors.append(
            "Normative Rule Context unreviewed assets are not allowed "
            f"(allow_unreviewed_assets=false): {unreviewed_ids[:20]}"
        )
    elif unreviewed_ids:
        warnings.append(
            f"development-only Normative Rule Context assets present: {len(unreviewed_ids)}; "
            "paper_eligible=false"
        )

    return {
        "errors": errors,
        "warnings": warnings,
        "duplicate_ids": duplicates,
        "unreviewed_ids": unreviewed_ids,
        "empty_text_ids": empty_text_ids,
    }


def validate_knowledge_layer(
    *,
    config: ResourceBundleConfig,
    knowledge_directory: Path,
    evidence_chunks: list[dict[str, Any]],
    kg_triples: list[dict[str, Any]],
    evidence_file: Path | None,
    triple_file: Path | None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    dangling_triples: list[dict[str, Any]] = []

    if not config.knowledge_layer.enabled:
        return {
            "errors": errors,
            "warnings": warnings,
            "duplicate_chunk_ids": [],
            "duplicate_triple_ids": [],
            "dangling_triples": dangling_triples,
        }

    if not knowledge_directory.is_dir():
        errors.append(
            f"Knowledge-Evidence Context knowledge directory missing: {knowledge_directory.as_posix()}"
        )
        return {
            "errors": errors,
            "warnings": warnings,
            "duplicate_chunk_ids": [],
            "duplicate_triple_ids": [],
            "dangling_triples": dangling_triples,
        }

    if evidence_file is None or not evidence_file.is_file():
        errors.append(
            "Knowledge-Evidence Context evidence file missing; checked candidates "
            f"{list(config.knowledge_layer.evidence_file_candidates)} under "
            f"{knowledge_directory.as_posix()}"
        )
    else:
        try:
            for line_no, line in enumerate(
                evidence_file.read_text(encoding="utf-8").splitlines(), start=1
            ):
                if not line.strip():
                    continue
                json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(
                f"Knowledge-Evidence Context evidence JSONL parse error in {evidence_file.name}:{line_no}: "
                f"{exc.msg}"
            )

    if not evidence_chunks:
        errors.append("Knowledge-Evidence Context evidence layer enabled but no valid evidence records were loaded")

    chunk_ids: list[str] = []
    empty_chunk_ids: list[str] = []
    unreviewed_chunk_ids: list[str] = []
    chunk_id_set: set[str] = set()

    for record in evidence_chunks:
        chunk_id = str(record.get("_chunk_id") or get_chunk_id(record))
        chunk_ids.append(chunk_id)
        chunk_id_set.add(chunk_id)
        text = str(record.get("_chunk_text") or get_chunk_text(record) or "").strip()
        if not text:
            empty_chunk_ids.append(chunk_id)
        if is_unreviewed_record(record):
            unreviewed_chunk_ids.append(chunk_id)

    duplicate_chunk_ids = _duplicate_ids(chunk_ids)
    if duplicate_chunk_ids:
        errors.append(f"Knowledge-Evidence Context duplicate evidence chunk IDs: {duplicate_chunk_ids[:20]}")
    if empty_chunk_ids:
        errors.append(f"Knowledge-Evidence Context evidence chunks with empty text: {empty_chunk_ids[:20]}")
    if unreviewed_chunk_ids and not config.safety.allow_unreviewed_assets:
        errors.append(
            "Knowledge-Evidence Context unreviewed evidence assets are not allowed "
            f"(allow_unreviewed_assets=false): {unreviewed_chunk_ids[:20]}"
        )
    elif unreviewed_chunk_ids:
        warnings.append(
            f"development-only Knowledge-Evidence Context evidence assets present: {len(unreviewed_chunk_ids)}; "
            "paper_eligible=false"
        )

    if config.knowledge_layer.require_triples and (
        triple_file is None or not triple_file.is_file()
    ):
        errors.append(
            "Knowledge-Evidence Context triples required (require_triples=true) but no triple file found; "
            f"checked {list(config.knowledge_layer.triple_file_candidates)}"
        )
    elif triple_file is not None and triple_file.is_file():
        try:
            for line_no, line in enumerate(
                triple_file.read_text(encoding="utf-8").splitlines(), start=1
            ):
                if not line.strip():
                    continue
                json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(
                f"Knowledge-Evidence Context triple JSONL parse error in {triple_file.name}:{line_no}: "
                f"{exc.msg}"
            )

    if config.knowledge_layer.require_triples and not kg_triples:
        errors.append("Knowledge-Evidence Context triples required but no valid triple records were loaded")

    triple_ids: list[str] = []
    unreviewed_triple_ids: list[str] = []
    for record in kg_triples:
        triple_id = str(record.get("_triple_id") or get_triple_id(record))
        triple_ids.append(triple_id)
        if is_unreviewed_record(record):
            unreviewed_triple_ids.append(triple_id)
        linked = list(record.get("_linked_chunk_ids") or get_triple_chunk_ids(record))
        missing = [chunk_id for chunk_id in linked if chunk_id not in chunk_id_set]
        if missing:
            dangling_triples.append(
                {
                    "triple_id": triple_id,
                    "missing_chunk_ids": missing,
                    "triple_text": str(
                        record.get("_triple_text") or get_triple_text(record) or ""
                    )[:200],
                }
            )

    duplicate_triple_ids = _duplicate_ids(triple_ids)
    if duplicate_triple_ids:
        errors.append(f"Knowledge-Evidence Context duplicate triple IDs: {duplicate_triple_ids[:20]}")
    if unreviewed_triple_ids and not config.safety.allow_unreviewed_assets:
        errors.append(
            "Knowledge-Evidence Context unreviewed triple assets are not allowed "
            f"(allow_unreviewed_assets=false): {unreviewed_triple_ids[:20]}"
        )
    elif unreviewed_triple_ids:
        warnings.append(
            f"development-only Knowledge-Evidence Context triple assets present: {len(unreviewed_triple_ids)}; "
            "paper_eligible=false"
        )
    if dangling_triples:
        message = (
            f"Knowledge-Evidence Context dangling triples reported: {len(dangling_triples)} "
            "(linked chunk IDs missing from evidence corpus)"
        )
        if not config.safety.allow_unreviewed_assets or config.knowledge_layer.require_triples:
            errors.append(message)
        else:
            warnings.append(message)

    return {
        "errors": errors,
        "warnings": warnings,
        "duplicate_chunk_ids": duplicate_chunk_ids,
        "duplicate_triple_ids": duplicate_triple_ids,
        "dangling_triples": dangling_triples,
        "unreviewed_chunk_ids": unreviewed_chunk_ids,
        "unreviewed_triple_ids": unreviewed_triple_ids,
        "empty_chunk_ids": empty_chunk_ids,
    }


def validate_dynamic_layer(
    *,
    config: ResourceBundleConfig,
    snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    dynamic = config.dynamic_layer
    if not dynamic.enabled:
        return {"errors": errors, "warnings": warnings}

    if dynamic.default_backend == "default_mock" and not dynamic.allow_default_mock:
        errors.append(
            "Operational State Context default_backend=default_mock is not allowed when "
            "allow_default_mock=false"
        )

    if (
        dynamic.default_backend == "case_snapshot"
        and not dynamic.allow_case_snapshot
    ):
        errors.append(
            "Operational State Context default_backend=case_snapshot is not allowed when "
            "allow_case_snapshot=false"
        )

    if snapshot is None:
        return {"errors": errors, "warnings": warnings}

    if not isinstance(snapshot, dict):
        errors.append("Operational State Context snapshot must be a JSON object")
        return {"errors": errors, "warnings": warnings}

    source = snapshot.get("source")
    if not (isinstance(source, str) and source.strip()):
        errors.append("Operational State Context snapshot missing required source field")

    if snapshot.get("is_realtime") is True:
        errors.append("Operational State Context snapshot must not claim realtime (is_realtime=true)")

    for key in ("timestamp", "captured_at", "updated_at", "as_of"):
        value = snapshot.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or not ISO_TIMESTAMP_RE.match(value.strip()):
            errors.append(f"Operational State Context snapshot timestamp field '{key}' has invalid format")

    return {"errors": errors, "warnings": warnings}


def build_validation_report(
    *,
    config: ResourceBundleConfig,
    rule_directory: Path,
    knowledge_directory: Path,
    rule_records: list[dict[str, Any]],
    evidence_chunks: list[dict[str, Any]],
    kg_triples: list[dict[str, Any]],
    rule_files: list[Path],
    evidence_file: Path | None,
    triple_file: Path | None,
    snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    rule_report = validate_rule_layer(
        config=config,
        rule_directory=rule_directory,
        rule_records=rule_records,
        rule_files=rule_files,
    )
    knowledge_report = validate_knowledge_layer(
        config=config,
        knowledge_directory=knowledge_directory,
        evidence_chunks=evidence_chunks,
        kg_triples=kg_triples,
        evidence_file=evidence_file,
        triple_file=triple_file,
    )
    dynamic_report = validate_dynamic_layer(config=config, snapshot=snapshot)

    errors = (
        list(rule_report.get("errors") or [])
        + list(knowledge_report.get("errors") or [])
        + list(dynamic_report.get("errors") or [])
    )
    warnings = (
        list(rule_report.get("warnings") or [])
        + list(knowledge_report.get("warnings") or [])
        + list(dynamic_report.get("warnings") or [])
    )

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "rule_layer": rule_report,
        "knowledge_layer": knowledge_report,
        "dynamic_layer": dynamic_report,
        "dangling_triples": list(knowledge_report.get("dangling_triples") or []),
        "paper_eligible": bool(
            not config.safety.allow_unreviewed_assets
            and config.knowledge_layer.require_triples
            and not errors
        ),
    }


def validate_resource_bundle(
    config_or_bundle: ResourceBundleConfig | LoadedResourceBundle | dict[str, Any],
    *,
    snapshot: dict[str, Any] | None = None,
) -> None:
    """Validate schema + Normative Rule / Knowledge-Evidence / Operational State checks. Raises ValueError on failure."""

    if isinstance(config_or_bundle, LoadedResourceBundle):
        report = config_or_bundle.validation_report or build_validation_report(
            config=config_or_bundle.config,
            rule_directory=config_or_bundle.rule_directory,
            knowledge_directory=config_or_bundle.knowledge_directory,
            rule_records=config_or_bundle.rule_records,
            evidence_chunks=config_or_bundle.evidence_chunks,
            kg_triples=config_or_bundle.kg_triples,
            rule_files=list(config_or_bundle.rule_files),
            evidence_file=config_or_bundle.evidence_file,
            triple_file=config_or_bundle.triple_file,
            snapshot=snapshot,
        )
        if report.get("errors"):
            raise ValueError("; ".join(str(item) for item in report["errors"]))
        return

    if isinstance(config_or_bundle, dict):
        validate_against_schema(config_or_bundle)
        # Dict-only validation covers schema; asset checks need a loaded bundle.
        safety = config_or_bundle.get("safety") or {}
        if safety.get("real_world_execution_allowed") is not False:
            raise ValueError("safety.real_world_execution_allowed must be false")
        if safety.get("allow_runtime_asset_mutation") is not False:
            raise ValueError("safety.allow_runtime_asset_mutation must be false")
        dynamic = config_or_bundle.get("dynamic_layer") or {}
        if (
            dynamic.get("default_backend") == "default_mock"
            and dynamic.get("allow_default_mock") is False
        ):
            raise ValueError(
                "Operational State Context default_backend=default_mock is not allowed when "
                "allow_default_mock=false"
            )
        return

    if isinstance(config_or_bundle, ResourceBundleConfig):
        # Config without loaded assets: schema-equivalent structural checks only.
        if config_or_bundle.safety.real_world_execution_allowed is not False:
            raise ValueError("safety.real_world_execution_allowed must be false")
        if config_or_bundle.safety.allow_runtime_asset_mutation is not False:
            raise ValueError("safety.allow_runtime_asset_mutation must be false")
        dynamic_report = validate_dynamic_layer(
            config=config_or_bundle, snapshot=snapshot
        )
        if dynamic_report.get("errors"):
            raise ValueError("; ".join(dynamic_report["errors"]))
        return

    raise TypeError(
        "validate_resource_bundle expects ResourceBundleConfig, "
        "LoadedResourceBundle, or dict"
    )
