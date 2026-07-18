"""Unified deterministic resource-health audit for 4A/4B/4C bundles."""

from __future__ import annotations

from collections import Counter
from typing import Any

from fire_agent_demo.runtime.stages.context.evidence.knowledge.evidence_retriever import (
    get_chunk_id,
    get_triple_chunk_ids,
    get_triple_id,
)
from fire_agent_demo.runtime.stages.context.evidence.knowledge.rule_matcher import get_record_id
from fire_agent_demo.resources.models import LoadedResourceBundle
from fire_agent_demo.resources.validation import compute_review_counts


def _ratio(numerator: int, denominator: int) -> float | None:
    return None if denominator == 0 else round(numerator / denominator, 6)


def _duplicates(values: list[str]) -> list[str]:
    return sorted(key for key, count in Counter(values).items() if count > 1)


def _rule_source_chunk_id(record: dict[str, Any]) -> str:
    source = record.get("source") if isinstance(record.get("source"), dict) else {}
    return str(record.get("source_chunk_id") or source.get("source_chunk_id") or "").strip()


def build_resource_health_report(
    bundle: LoadedResourceBundle,
    *,
    expected_bundle_fingerprint: str | None = None,
) -> dict[str, Any]:
    """Return machine-readable health metrics without changing loaded assets."""

    rules = bundle.rule_records
    chunks = bundle.evidence_chunks
    triples = bundle.kg_triples
    chunk_ids = [str(item.get("_chunk_id") or get_chunk_id(item)) for item in chunks]
    chunk_id_set = set(chunk_ids)
    rule_ids = [
        str(item.get("_record_id") or get_record_id(item, str(item.get("_record_kind") or "rule"), index))
        for index, item in enumerate(rules, start=1)
    ]
    triple_ids = [str(item.get("_triple_id") or get_triple_id(item)) for item in triples]

    orphan_rules = [
        rule_ids[index]
        for index, item in enumerate(rules)
        if not _rule_source_chunk_id(item) or _rule_source_chunk_id(item) not in chunk_id_set
    ]
    orphan_triples = [
        triple_ids[index]
        for index, item in enumerate(triples)
        if not get_triple_chunk_ids(item)
        or any(chunk_id not in chunk_id_set for chunk_id in get_triple_chunk_ids(item))
    ]

    page_complete = sum(
        item.get("page_start") is not None and item.get("page_end") is not None
        for item in chunks
    )
    hash_complete = sum(
        bool(str(item.get("content_sha256") or item.get("source_hash") or "").strip())
        for item in chunks
    )
    provenance_complete = sum(
        bool(str(item.get("source_id") or "").strip())
        and item.get("page_start") is not None
        and bool(str(item.get("content_sha256") or item.get("source_hash") or "").strip())
        for item in chunks
    )
    rule_provenance_complete = sum(
        bool(_rule_source_chunk_id(item))
        and _rule_source_chunk_id(item) in chunk_id_set
        for item in rules
    )
    review_counts = compute_review_counts(rules + chunks + triples)
    invalid_schema_count = sum(
        len(section.get("errors") or [])
        for section in (
            bundle.validation_report.get("rule_layer") or {},
            bundle.validation_report.get("knowledge_layer") or {},
            bundle.validation_report.get("dynamic_layer") or {},
        )
    )
    actual_fingerprint = str(bundle.manifest.get("resource_bundle_sha256") or "")
    fingerprint_matches = (
        True
        if expected_bundle_fingerprint is None
        else actual_fingerprint == expected_bundle_fingerprint
    )
    blocking_errors = list(bundle.validation_report.get("errors") or [])
    if not fingerprint_matches:
        blocking_errors.append("resource bundle fingerprint mismatch")

    duplicate_ids = {
        "rules": _duplicates(rule_ids),
        "evidence_chunks": _duplicates(chunk_ids),
        "triples": _duplicates(triple_ids),
    }
    formal = not bundle.config.safety.allow_unreviewed_assets
    paper_eligible = bool(
        formal
        and bundle.config.knowledge_layer.require_triples
        and not blocking_errors
        and sum(review_counts[key] for key in ("candidate", "missing", "other")) == 0
    )

    from fire_agent_demo.runtime.stages.context.state.runtime_state.temporal import adapt_snapshot_to_observations
    from fire_agent_demo.runtime.stages.context.tools.tool_runner import load_dynamic_state_with_backend

    dynamic_snapshot = load_dynamic_state_with_backend(
        backend=bundle.config.dynamic_layer.default_backend
        if bundle.config.dynamic_layer.enabled
        else "disabled"
    )
    dynamic_observations = adapt_snapshot_to_observations(dynamic_snapshot)

    return {
        "schema_version": "escp-resource-health-v1",
        "bundle_id": bundle.config.bundle_id,
        "mode": "formal" if formal else "development",
        "paper_eligible": paper_eligible,
        "resource_fingerprint": actual_fingerprint,
        "expected_resource_fingerprint": expected_bundle_fingerprint,
        "fingerprint_matches": fingerprint_matches,
        "counts": {
            "rule_count": len(rules),
            "evidence_chunk_count": len(chunks),
            "triple_count": len(triples),
            "dynamic_state_count": len(dynamic_observations),
            "observation_count": len(dynamic_observations),
            "orphan_rule_count": len(orphan_rules),
            "orphan_triple_count": len(orphan_triples),
            "duplicate_id_count": sum(len(items) for items in duplicate_ids.values()),
            "invalid_schema_count": invalid_schema_count,
        },
        "review_counts": review_counts,
        "completeness": {
            "source_chunk_id_resolvable_rate": _ratio(len(rules) - len(orphan_rules), len(rules)),
            "rule_provenance_completeness": _ratio(rule_provenance_complete, len(rules)),
            "evidence_provenance_completeness": _ratio(provenance_complete, len(chunks)),
            "page_metadata_completeness": _ratio(page_complete, len(chunks)),
            "source_hash_completeness": _ratio(hash_complete, len(chunks)),
            "review_status_completeness": _ratio(
                len(rules) + len(chunks) + len(triples) - review_counts["missing"],
                len(rules) + len(chunks) + len(triples),
            ),
        },
        "orphan_rule_ids": orphan_rules,
        "orphan_triple_ids": orphan_triples,
        "duplicate_ids": duplicate_ids,
        "candidate_diagnostics": bundle.candidate_diagnostics,
        "warnings": list(bundle.validation_report.get("warnings") or []),
        "blocking_errors": blocking_errors,
        "healthy_for_development": not blocking_errors,
        "real_world_execution_allowed": False,
    }


def assert_resource_health(report: dict[str, Any], *, formal: bool = False) -> None:
    errors = list(report.get("blocking_errors") or [])
    if formal and not report.get("paper_eligible"):
        errors.append("formal resource bundle is not paper eligible")
    if errors:
        raise ValueError("; ".join(dict.fromkeys(str(item) for item in errors)))
