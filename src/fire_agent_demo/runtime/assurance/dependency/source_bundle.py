"""Build the compiler source bundle from existing structured authorities."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Iterable, Mapping

from ..contracts import NormalizedAssuranceRuntimeResult, PlanDependency, StateSnapshot
from ..contracts.common import stable_hash
from .contracts import DependencySourceBundle


def _records(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, (list, tuple)):
        return []
    return [deepcopy(item) for item in value if isinstance(item, dict)]


def _deduplicate(
    records: Iterable[dict[str, Any]], *id_fields: str
) -> tuple[dict[str, Any], ...]:
    result: dict[tuple[str, str], dict[str, Any]] = {}
    for record in records:
        identifier = next(
            (str(record.get(field)) for field in id_fields if record.get(field)),
            stable_hash(record),
        )
        version = str(
            record.get("source_version")
            or record.get("version")
            or record.get("source_hash")
            or ""
        )
        result[(identifier, version)] = deepcopy(record)
    return tuple(result[key] for key in sorted(result))


def _support_records(
    normalized: NormalizedAssuranceRuntimeResult, key: str
) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for proof in normalized.action_supports:
        for support in _records(proof.get(key)):
            record = (
                deepcopy(support.get("record"))
                if isinstance(support.get("record"), dict)
                else {}
            )
            if support.get("id"):
                if key == "rule_supports":
                    record.setdefault("rule_id", support["id"])
                elif key == "evidence_supports":
                    record.setdefault("evidence_id", support["id"])
                elif key == "state_supports":
                    record.setdefault("state_id", support["id"])
            record.setdefault("support_binding", deepcopy(support))
            record.setdefault("bound_action_id", proof.get("action_id"))
            result.append(record)
    return result


def _state_snapshot_records(snapshot: StateSnapshot | None) -> list[dict[str, Any]]:
    if snapshot is None:
        return []
    records: list[dict[str, Any]] = []
    for entity_id, raw in sorted(snapshot.entity_states.items()):
        record = deepcopy(raw)
        record.setdefault("entity_id", entity_id)
        record.setdefault("state_id", record.get("observation_id") or entity_id)
        record.setdefault("snapshot_id", snapshot.snapshot_id)
        record.setdefault("source_version", snapshot.source_versions.get(entity_id))
        record.setdefault(
            "observed_at", record.get("observed_at") or snapshot.captured_at
        )
        freshness = snapshot.freshness_summary.get(entity_id)
        if freshness is not None:
            record.setdefault("freshness", freshness)
        if entity_id in snapshot.conflict_summary:
            record.setdefault("unresolved_conflict", True)
        records.append(record)
    return records


def _release_policy(normalized: NormalizedAssuranceRuntimeResult) -> dict[str, Any]:
    selected = {str(step.get("action_id")) for step in normalized.plan_steps}
    safety_status = str(normalized.safety_verification.get("decision_status") or "")
    final_status = str(
        normalized.final_gate_result.get("release_status")
        or normalized.final_gate_result.get("final_status")
        or ""
    )
    required = {
        str(item.get("confirmation_id"))
        for item in normalized.hitl_requirements
        if item.get("confirmation_id")
    }
    approved: set[str] = set()
    rejected: set[str] = set()
    pending: set[str] = set()
    for receipt in normalized.hitl_receipts:
        approved.update(
            str(item) for item in receipt.get("approved_confirmation_ids", [])
        )
        rejected.update(
            str(item) for item in receipt.get("rejected_confirmation_ids", [])
        )
        pending.update(
            str(item) for item in receipt.get("pending_confirmation_ids", [])
        )
    hitl_complete: bool | None
    if not required:
        hitl_complete = True
    elif not normalized.hitl_receipts:
        hitl_complete = None
    else:
        hitl_complete = required.issubset(approved) and not rejected and not pending
    proof_complete: bool | None = None
    if len(normalized.action_supports) == len(normalized.plan_steps):
        proof_complete = all(
            str(item.get("support_status")) == "verified"
            for item in normalized.action_supports
        )
    return {
        "policy_schema_version": "existing-release-obligations-v1",
        "safety_passed": (
            safety_status in {"approved", "approved_with_confirmation"}
            if safety_status
            else None
        ),
        "hitl_complete": hitl_complete,
        "proof_complete": proof_complete,
        "mandatory_actions_present": set(normalized.mandatory_actions).issubset(
            selected
        ),
        "plan_ordering_valid": not any(
            item.startswith(("ordering_", "cyclic_ordering"))
            for item in normalized.normalization_errors
        ),
        "final_gate_released": (
            normalized.final_gate_result.get("action_briefing_released") is True
            and final_status in {"released", "released_with_disclosures"}
        )
        if normalized.final_gate_result
        else None,
        "blocked_actions_absent": not bool(selected & set(normalized.blocked_actions)),
        "forbidden_actions_absent": not bool(
            selected & set(normalized.forbidden_actions)
        ),
        "required_confirmation_ids": sorted(required),
        "final_gate_status": final_status,
        "source_version": normalized.verifier_versions.get("final_gate"),
    }


def build_dependency_source_bundle(
    normalized: NormalizedAssuranceRuntimeResult,
    *,
    state_snapshot: StateSnapshot | None,
    runtime_result: Mapping[str, Any] | None = None,
    explicit_dependencies: Iterable[PlanDependency] = (),
) -> DependencySourceBundle:
    """Collect structured sources without performing dependency inference."""
    runtime = runtime_result if isinstance(runtime_result, Mapping) else {}
    registry = runtime.get("evidence_registry")
    if not isinstance(registry, Mapping):
        registry = {}
    rules = _records(registry.get("rules")) + _support_records(
        normalized, "rule_supports"
    )
    evidence = _records(registry.get("evidence")) + _support_records(
        normalized, "evidence_supports"
    )
    states = (
        _records(registry.get("states"))
        + _support_records(normalized, "state_supports")
        + _state_snapshot_records(state_snapshot)
    )
    aliases: dict[str, str] = {}
    for action in normalized.action_catalog:
        canonical = str(action.get("action_id") or "")
        for alias in action.get("aliases", []):
            alias_text = str(alias)
            existing = aliases.get(alias_text)
            if existing is not None and existing != canonical:
                raise ValueError(f"conflicting action alias {alias_text!r}")
            aliases[alias_text] = canonical
        original = action.get("action_reference")
        if original and str(original) != canonical:
            original_text = str(original)
            existing = aliases.get(original_text)
            if existing is not None and existing != canonical:
                raise ValueError(f"conflicting action alias {original_text!r}")
            aliases[original_text] = canonical
    rule_bundle_version = str(registry.get("rule_bundle_version") or "") or (
        stable_hash(
            sorted(
                (
                    str(item.get("rule_id") or item.get("id")),
                    str(
                        item.get("source_version")
                        or item.get("source_hash")
                        or "UNKNOWN"
                    ),
                )
                for item in rules
            )
        )
        if rules
        else None
    )
    evidence_index_version = str(registry.get("evidence_index_version") or "") or (
        stable_hash(
            sorted(
                (
                    str(
                        item.get("evidence_id")
                        or item.get("chunk_id")
                        or item.get("id")
                    ),
                    str(
                        item.get("source_version")
                        or item.get("source_hash")
                        or "UNKNOWN"
                    ),
                )
                for item in evidence
            )
        )
        if evidence
        else None
    )
    resource_versions: dict[str, str | None] = {
        "RESOURCE_BUNDLE": normalized.resource_bundle_version,
        "POLICY_BUNDLE": normalized.policy_bundle_version,
        "ACTION_CATALOG": str(
            normalized.source_artifacts.get("action_catalog_hash") or ""
        )
        or None,
        "RULE_BUNDLE": rule_bundle_version,
        "EVIDENCE_INDEX": evidence_index_version,
    }
    resource_versions.update(
        {
            f"VERIFIER_{key.upper()}": value
            for key, value in normalized.verifier_versions.items()
        }
    )
    return DependencySourceBundle(
        action_catalog=tuple(deepcopy(normalized.action_catalog)),
        rule_registry=_deduplicate(rules, "rule_id", "id"),
        evidence_registry=_deduplicate(evidence, "evidence_id", "chunk_id", "id"),
        state_records=_deduplicate(states, "state_id", "observation_id", "entity_id"),
        hitl_requirements=tuple(deepcopy(normalized.hitl_requirements)),
        hitl_receipts=tuple(deepcopy(normalized.hitl_receipts)),
        resource_versions=dict(sorted(resource_versions.items())),
        release_policy=_release_policy(normalized),
        explicit_dependencies=tuple(item.to_dict() for item in explicit_dependencies),
        aliases=dict(sorted(aliases.items())),
    )


__all__ = ["build_dependency_source_bundle"]
