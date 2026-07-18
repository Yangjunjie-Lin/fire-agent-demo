"""Claim-level citations bound to Deterministic Safety Assurance action decisions and registry IDs."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.serialization import canonical_sha256


def build_citations(
    units: list[dict[str, Any]],
    *,
    evidence_registry_ids: list[str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    known = set(str(item) for item in evidence_registry_ids)
    citations: list[dict[str, Any]] = []
    unresolved: list[str] = []
    for unit in units:
        action_id = unit.get("action_id")
        if not action_id:
            continue
        sources = [
            ("rule", source_id)
            for source_id in unit.get("rule_ids", [])
        ] + [
            ("evidence", source_id)
            for source_id in unit.get("evidence_ids", [])
        ] + [
            ("state", source_id)
            for source_id in unit.get("state_ids", [])
        ]
        for source_type, source_id in sources:
            if source_id not in known:
                unresolved.append(str(source_id))
                continue
            seed = {
                "content_unit_id": unit["content_unit_id"],
                "action_id": action_id,
                "source_type": source_type,
                "source_id": source_id,
            }
            citations.append(
                {
                    "citation_id": "CIT_" + canonical_sha256(seed)[:24].upper(),
                    "content_unit_id": unit["content_unit_id"],
                    "claim_type": unit["claim_type"],
                    "action_id": action_id,
                    "source_type": source_type,
                    "source_id": source_id,
                    "registry_path": (
                        f"evidence_registry.{source_type}_ids[id={source_id}]"
                    ),
                    "support_status": "resolved",
                    "supports_section": unit["section"],
                    "supports_claim": True,
                    "public_label": f"{source_type}:{source_id}",
                    "real_world_execution_allowed": False,
                }
            )
    citations.sort(key=lambda item: item["citation_id"])
    duplicate_ids = len({item["citation_id"] for item in citations}) != len(citations)
    supported_actions = sorted(
        {
            str(item["action_id"])
            for item in citations
            if item.get("supports_claim") is True
        }
    )
    return citations, {
        "valid": not unresolved and not duplicate_ids,
        "unresolved_source_ids": sorted(set(unresolved)),
        "duplicate_citation_ids": duplicate_ids,
        "supported_action_ids": supported_actions,
        "real_world_execution_allowed": False,
    }


def verify_citations(
    citations: list[dict[str, Any]],
    *,
    units: list[dict[str, Any]],
    evidence_registry_ids: list[str],
) -> bool:
    expected, audit = build_citations(
        units, evidence_registry_ids=evidence_registry_ids
    )
    return audit["valid"] is True and expected == citations


__all__ = ["build_citations", "verify_citations"]
