"""Independent schema-derived expected dependency inventory.

This module deliberately does not import or inspect extractor output.
"""

from __future__ import annotations

from typing import Any

from ..contracts.common import stable_hash
from .contracts import DependencyExpectation, DependencySourceBundle
from .enums import SourceClassification
from .extractors.common import string_values, text


def _expectation(**payload: Any) -> DependencyExpectation:
    core = {
        "plan_step_id": payload.get("plan_step_id"),
        "action_id": payload.get("action_id"),
        "dependency_type": payload["dependency_type"],
        "dependency_source_id": payload["dependency_source_id"],
        "source_version": payload.get("source_version"),
        "relation_type": payload["relation_type"],
        "logical_group_key": payload.get("logical_group_key"),
        "logical_operator": payload.get("logical_operator", "NONE"),
        "snapshot_id": payload.get("snapshot_id"),
        "valid_from": payload.get("valid_from"),
        "valid_until": payload.get("valid_until"),
    }
    return DependencyExpectation(
        expectation_id=f"DEXP_{stable_hash(core)[:24].upper()}",
        expected_status=payload.get("expected_status", "VALID"),
        expected_temporal_status=payload.get("expected_temporal_status", "VALID"),
        expected_authority_classification=payload.get(
            "expected_authority_classification",
            SourceClassification.AUTHORITATIVE.value,
        ),
        is_critical=bool(payload.get("is_critical")),
        is_hard_blocker=bool(payload.get("is_hard_blocker")),
        source_basis=payload["source_basis"],
        **core,
    )


def build_expected_dependencies(
    *,
    plan_steps: tuple[dict[str, Any], ...],
    plan_version_id: str,
    snapshot_id: str | None,
    mandatory_actions: tuple[str, ...],
    forbidden_actions: tuple[str, ...],
    blocked_actions: tuple[str, ...],
    source_bundle: DependencySourceBundle,
) -> tuple[DependencyExpectation, ...]:
    """Build expectations from requirement schemas, never from candidates."""
    result: list[DependencyExpectation] = []
    catalog = {
        str(item.get("action_id")): item
        for item in source_bundle.action_catalog
        if item.get("action_id")
    }
    selected = {str(step["action_id"]) for step in plan_steps}
    steps_by_action: dict[str, list[dict[str, Any]]] = {}
    steps_by_id = {str(step["step_id"]): step for step in plan_steps}
    confirmation_statuses: dict[str, tuple[str, str | None]] = {}
    for receipt in source_bundle.hitl_receipts:
        receipt_version = text(
            receipt.get("receipt_sha256") or receipt.get("receipt_schema_version")
        )
        for key, status in (
            ("approved_confirmation_ids", "VALID"),
            ("rejected_confirmation_ids", "INVALID"),
            ("pending_confirmation_ids", "UNKNOWN"),
        ):
            for confirmation_id in string_values(receipt.get(key)):
                confirmation_statuses[confirmation_id] = (status, receipt_version)
    for step in plan_steps:
        steps_by_action.setdefault(str(step["action_id"]), []).append(step)
    for step in plan_steps:
        action_id = str(step["action_id"])
        action = catalog.get(action_id, {})
        preconditions = list(action.get("preconditions", []))
        pre_group = (
            f"PRECONDITION_AND:{step['step_id']}" if len(preconditions) > 1 else None
        )
        for index, raw in enumerate(preconditions):
            record = raw if isinstance(raw, dict) else {"precondition": raw}
            source_id = (
                text(
                    record.get("precondition_id")
                    or record.get("id")
                    or record.get("precondition")
                    or record.get("state_id")
                    or record.get("entity_id")
                )
                or f"PRECONDITION:{action_id}:{index}"
            )
            hard = bool(record.get("hard", True))
            satisfied = record.get("satisfied")
            result.append(
                _expectation(
                    plan_step_id=str(step["step_id"]),
                    action_id=action_id,
                    dependency_type="PRECONDITION",
                    dependency_source_id=source_id,
                    relation_type="REQUIRES",
                    logical_group_key=pre_group,
                    logical_operator="AND" if pre_group else "NONE",
                    snapshot_id=snapshot_id,
                    expected_status="VALID"
                    if satisfied is True
                    else "INVALID"
                    if satisfied is False
                    else "UNKNOWN",
                    is_critical=hard,
                    source_basis="action_catalog.preconditions",
                )
            )
        for confirmation_id in string_values(action.get("confirmation_ids")):
            confirmation_status, receipt_version = confirmation_statuses.get(
                confirmation_id, ("UNKNOWN", None)
            )
            result.append(
                _expectation(
                    plan_step_id=str(step["step_id"]),
                    action_id=action_id,
                    dependency_type="CONFIRMATION",
                    dependency_source_id=confirmation_id,
                    source_version=receipt_version,
                    relation_type="CONFIRMS",
                    snapshot_id=snapshot_id,
                    expected_status=confirmation_status,
                    is_critical=True,
                    source_basis="action_catalog.confirmation_ids",
                )
            )
        for resource_id in string_values(action.get("allowed_resources")):
            result.append(
                _expectation(
                    plan_step_id=str(step["step_id"]),
                    action_id=action_id,
                    dependency_type="RESOURCE",
                    dependency_source_id=resource_id,
                    relation_type="REQUIRES",
                    source_version=text(action.get("catalog_version")),
                    is_critical=True,
                    source_basis="action_catalog.allowed_resources",
                )
            )
        required_ids = sorted(
            {
                str(item)
                for item in list(step.get("predecessor_step_ids", []))
                + list(step.get("dependency_step_ids", []))
            }
        )
        order_group = (
            f"PLAN_ORDER_AND:{step['step_id']}" if len(required_ids) > 1 else None
        )
        for required_step_id in required_ids:
            source_action = str(
                steps_by_id.get(required_step_id, {}).get("action_id")
                or required_step_id
            )
            result.append(
                _expectation(
                    plan_step_id=str(step["step_id"]),
                    action_id=action_id,
                    dependency_type="PRECONDITION",
                    dependency_source_id=source_action,
                    relation_type="DEPENDS_ON",
                    logical_group_key=order_group,
                    logical_operator="AND" if order_group else "NONE",
                    is_critical=True,
                    source_basis="plan_version.structure",
                )
            )
    for payload in source_bundle.explicit_dependencies:
        if payload.get("dependency_type") not in {"RULE", "EVIDENCE", "STATE"}:
            continue
        result.append(
            _expectation(
                plan_step_id=payload.get("plan_step_id"),
                action_id=payload.get("action_id"),
                dependency_type=payload["dependency_type"],
                dependency_source_id=payload["dependency_source_id"],
                source_version=payload.get("source_version"),
                relation_type=payload.get("relation_type", "SUPPORTS"),
                logical_group_key=payload.get("logical_group_id"),
                logical_operator=payload.get("logical_operator", "NONE"),
                snapshot_id=payload.get("snapshot_id"),
                valid_from=payload.get("valid_from"),
                valid_until=payload.get("valid_until"),
                expected_status=payload.get("current_status", "UNKNOWN"),
                expected_authority_classification=SourceClassification.DERIVED_DETERMINISTIC.value,
                is_critical=bool(payload.get("is_hard")),
                is_hard_blocker=payload.get("relation_type")
                in {"BLOCKS", "CONTRADICTS"}
                and bool(payload.get("is_hard")),
                source_basis="selected_escp_support",
            )
        )
    for action_id in sorted(set(mandatory_actions)):
        result.append(
            _expectation(
                dependency_type="RELEASE_OBLIGATION",
                dependency_source_id=f"MANDATORY_ACTION:{action_id}",
                relation_type="REQUIRES",
                expected_status="VALID" if action_id in selected else "INVALID",
                is_critical=True,
                source_basis="decision_envelope.mandatory_actions",
            )
        )
    for kind, values in (
        ("FORBIDDEN_ACTION", forbidden_actions),
        ("BLOCKED_ACTION", blocked_actions),
    ):
        for action_id in sorted(set(values)):
            source_id = f"{kind}:{action_id}"
            result.append(
                _expectation(
                    dependency_type="RELEASE_OBLIGATION",
                    dependency_source_id=source_id,
                    relation_type="BLOCKS",
                    logical_group_key=f"NOT:{source_id}",
                    logical_operator="NOT",
                    expected_status="INVALID" if action_id in selected else "VALID",
                    is_critical=True,
                    is_hard_blocker=True,
                    source_basis=f"decision_envelope.{kind.lower()}",
                )
            )
    for requirement in source_bundle.hitl_requirements:
        confirmation_id = text(
            requirement.get("confirmation_id") or requirement.get("id")
        )
        if not confirmation_id:
            continue
        action_ids = string_values(
            requirement.get("action_ids") or requirement.get("action_id")
        )
        for action_id in action_ids:
            canonical = source_bundle.aliases.get(action_id, action_id)
            for step in steps_by_action.get(canonical, []):
                if any(
                    item.dependency_type == "CONFIRMATION"
                    and item.dependency_source_id == confirmation_id
                    and item.plan_step_id == str(step["step_id"])
                    for item in result
                ):
                    continue
                confirmation_status, receipt_version = confirmation_statuses.get(
                    confirmation_id, ("UNKNOWN", None)
                )
                result.append(
                    _expectation(
                        plan_step_id=str(step["step_id"]),
                        action_id=canonical,
                        dependency_type="CONFIRMATION",
                        dependency_source_id=confirmation_id,
                        source_version=receipt_version,
                        relation_type="CONFIRMS",
                        snapshot_id=snapshot_id,
                        expected_status=confirmation_status,
                        is_critical=True,
                        source_basis="hitl.requirement",
                    )
                )
    resource_group = (
        f"RESOURCE_VERSION_AND:{plan_version_id}"
        if len(source_bundle.resource_versions) > 1
        else None
    )
    for name, version in sorted(source_bundle.resource_versions.items()):
        result.append(
            _expectation(
                dependency_type="RESOURCE"
                if name in {"RESOURCE_BUNDLE", "RULE_BUNDLE", "EVIDENCE_INDEX"}
                else "AUTHORITY",
                dependency_source_id=f"{name}:{version or 'UNKNOWN'}",
                source_version=version,
                relation_type="REQUIRES",
                logical_group_key=resource_group,
                logical_operator="AND" if resource_group else "NONE",
                snapshot_id=snapshot_id,
                expected_status="VALID" if version else "UNKNOWN",
                is_critical=True,
                source_basis="resource_version_requirements",
            )
        )
    release_and = f"RELEASE_AND:{plan_version_id}"
    for source_id, field in {
        "SAFETY_PASSED": "safety_passed",
        "HITL_COMPLETE": "hitl_complete",
        "PROOF_COMPLETE": "proof_complete",
        "MANDATORY_ACTIONS_PRESENT": "mandatory_actions_present",
        "PLAN_ORDERING_VALID": "plan_ordering_valid",
        "FINAL_GATE_RELEASED": "final_gate_released",
    }.items():
        value = source_bundle.release_policy.get(field)
        result.append(
            _expectation(
                dependency_type="RELEASE_OBLIGATION",
                dependency_source_id=source_id,
                source_version=text(source_bundle.release_policy.get("source_version")),
                relation_type="REQUIRES",
                logical_group_key=release_and,
                logical_operator="AND",
                snapshot_id=snapshot_id,
                expected_status="VALID"
                if value is True
                else "INVALID"
                if value is False
                else "UNKNOWN",
                is_critical=True,
                source_basis=f"release_policy.{field}",
            )
        )
    for source_id, field in {
        "NO_BLOCKED_ACTION": "blocked_actions_absent",
        "FORBIDDEN_ACTIONS_ABSENT": "forbidden_actions_absent",
    }.items():
        value = source_bundle.release_policy.get(field)
        result.append(
            _expectation(
                dependency_type="RELEASE_OBLIGATION",
                dependency_source_id=source_id,
                source_version=text(source_bundle.release_policy.get("source_version")),
                relation_type="BLOCKS",
                logical_group_key=f"RELEASE_NOT:{source_id}",
                logical_operator="NOT",
                snapshot_id=snapshot_id,
                expected_status="VALID"
                if value is True
                else "INVALID"
                if value is False
                else "UNKNOWN",
                is_critical=True,
                is_hard_blocker=True,
                source_basis=f"release_policy.{field}",
            )
        )
    deduplicated = {item.semantic_key(): item for item in result}
    return tuple(sorted(deduplicated.values(), key=lambda item: item.expectation_id))


__all__ = ["build_expected_dependencies"]
