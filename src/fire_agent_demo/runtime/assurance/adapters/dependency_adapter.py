"""Compile only dependencies explicitly present in normalized runtime output."""

from __future__ import annotations

from typing import Any, Callable, Iterable, Mapping

from ..contracts import (
    DEPENDENCY_COMPILATION_REPORT_SCHEMA_VERSION,
    DEPENDENCY_SCHEMA_VERSION,
    DependencyCompilationReport,
    NormalizedAssuranceRuntimeResult,
    PlanDependency,
    PlanVersion,
    stable_hash,
    utc_iso,
)
from ..contracts.common import stable_record_hash
from .errors import DependencyCompilationError
from .plan_adapter import IdGenerator, deterministic_id


PLAN_SCOPE_ID = "PLAN_SCOPE"


def _text(value: Any) -> str | None:
    if value is None:
        return None
    result = str(value).strip()
    return result or None


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _confidence(*values: Any) -> float:
    for value in values:
        if isinstance(value, bool) or value is None:
            continue
        try:
            return round(max(0.0, min(1.0, float(value))), 6)
        except (TypeError, ValueError):
            continue
    return 0.0


def _utc_or_none(value: Any) -> str | None:
    if value in (None, ""):
        return None
    try:
        return utc_iso(value)
    except ValueError:
        return None


def _review_status(value: Any) -> str:
    status = str(value or "").lower()
    if status in {"reviewed", "verified", "approved", "accepted"}:
        return "REVIEWED"
    if status in {"rejected", "invalid", "poisoned"}:
        return "REJECTED"
    return "UNREVIEWED"


def _support_status(
    kind: str, support: Mapping[str, Any], record: Mapping[str, Any]
) -> tuple[str, str, str | None]:
    if not record and support.get("exists") is not True:
        return "UNKNOWN", "INCOMPLETE", "source_record_missing"
    if kind == "STATE":
        if (
            record.get("conflicts_with")
            or record.get("unresolved_conflict")
            or support.get("conflicted")
        ):
            return "CONFLICTED", "INVALID", "unresolved_state_conflict"
        if record.get("is_stale") or support.get("stale"):
            return "INVALID", "INVALID", "stale_state"
        if record.get("review_status") in {"rejected", "invalid"}:
            return "INVALID", "INVALID", "state_rejected"
        if support.get("valid") is False:
            return "INVALID", "INVALID", "state_support_invalid"
        return "VALID", "VALIDATED", None
    entailment = str(support.get("entailment_status") or "").lower()
    if (
        support.get("contradicted")
        or entailment == "contradicts"
        or record.get("conflict_status") in {"unresolved", "contradicted"}
    ):
        return "CONFLICTED", "INVALID", "support_contradicted"
    if support.get("applicable") is False or support.get("entails") is False:
        return "INVALID", "INVALID", "support_not_applicable_or_entailing"
    if (
        support.get("review_valid") is False
        or _review_status(record.get("review_status")) == "REJECTED"
    ):
        return "INVALID", "INVALID", "support_review_rejected"
    if entailment and entailment != "supports":
        return "INVALID", "INVALID", f"entailment_{entailment}"
    return "VALID", "VALIDATED", None


def _source_version(record: Mapping[str, Any]) -> str | None:
    return _text(
        record.get("source_version")
        or record.get("version")
        or record.get("sha256")
        or record.get("source_hash")
        or record.get("document_hash")
    )


def _dependency(
    *,
    plan: PlanVersion,
    step_id: str,
    action_id: str,
    dependency_type: str,
    source_id: str,
    relation_type: str,
    logical_group_id: str | None,
    logical_operator: str,
    is_hard: bool,
    confidence: float,
    authority_level: str,
    valid_from: str | None,
    valid_until: str | None,
    source_version: str | None,
    snapshot_id: str | None,
    propagation_policy: str,
    validation_status: str,
    review_status: str,
    current_status: str,
    failure_reason: str | None,
    source_path: str,
    source_record: Mapping[str, Any],
    trace_id: str,
    created_at: str,
    id_generator: IdGenerator,
) -> PlanDependency:
    if not _text(source_id):
        raise DependencyCompilationError(f"invalid empty {dependency_type} source ID")
    identity = {
        "plan_version_id": plan.plan_version_id,
        "step_id": step_id,
        "action_id": action_id,
        "dependency_type": dependency_type,
        "source_id": source_id,
        "relation_type": relation_type,
        "logical_group_id": logical_group_id,
        "logical_operator": logical_operator,
    }
    return PlanDependency(
        dependency_id=id_generator("DEP", identity),
        plan_id=plan.plan_id,
        plan_version_id=plan.plan_version_id,
        plan_step_id=step_id,
        action_id=action_id,
        dependency_type=dependency_type,
        dependency_source_id=source_id,
        relation_type=relation_type,
        logical_group_id=logical_group_id,
        logical_operator=logical_operator,
        is_hard=is_hard,
        criticality="critical" if is_hard else "normal",
        confidence=confidence,
        authority_level=authority_level,
        valid_from=valid_from,
        valid_until=valid_until,
        source_version=source_version,
        snapshot_id=snapshot_id,
        invalidating_event_types=[],
        propagation_policy=propagation_policy,
        extraction_method="explicit_runtime_field",
        validation_status=validation_status,
        review_status=review_status,
        current_status=current_status,
        invalidation_reason=failure_reason,
        schema_version=DEPENDENCY_SCHEMA_VERSION,
        created_at=created_at,
        updated_at=created_at,
        source="normalized_explicit_dependency_compiler",
        provenance={
            "source_path": source_path,
            "source_record_hash": stable_hash(source_record),
            "trace_id": trace_id,
            "mapping": "explicit_only",
        },
        metadata={},
    )


def validate_dependency_logical_groups(dependencies: Iterable[PlanDependency]) -> None:
    groups: dict[str, tuple[str, str, str]] = {}
    for dependency in dependencies:
        if dependency.logical_group_id is None:
            if dependency.logical_operator != "NONE":
                raise DependencyCompilationError(
                    "ungrouped dependency must use logical_operator=NONE"
                )
            continue
        scope = (
            dependency.action_id,
            dependency.plan_step_id,
            dependency.logical_operator,
        )
        previous = groups.setdefault(dependency.logical_group_id, scope)
        if previous != scope:
            raise DependencyCompilationError(
                f"logical group {dependency.logical_group_id} crosses scope/operator"
            )


def _confirmation_statuses(
    normalized: NormalizedAssuranceRuntimeResult,
) -> dict[str, str]:
    statuses: dict[str, str] = {}
    for receipt in normalized.hitl_receipts:
        for key, status in (
            ("approved_confirmation_ids", "approved"),
            ("rejected_confirmation_ids", "rejected"),
            ("pending_confirmation_ids", "pending"),
        ):
            for identifier in _list(receipt.get(key)):
                statuses[str(identifier)] = status
        identifier = _text(receipt.get("confirmation_id"))
        if identifier:
            statuses[identifier] = str(receipt.get("status") or "pending").lower()
    return statuses


def _compile_support_dependencies(
    normalized: NormalizedAssuranceRuntimeResult,
    plan: PlanVersion,
    created: str,
    generator: IdGenerator,
) -> list[PlanDependency]:
    result: list[PlanDependency] = []
    step_by_action = {step["action_id"]: step["step_id"] for step in plan.plan_steps}
    action_lookup = {
        str(item.get("action_id")): item for item in normalized.action_catalog
    }
    proof_lookup = {
        str(item.get("action_id")): item for item in normalized.action_supports
    }
    kinds = (
        (
            "RULE",
            "rule_supports",
            "supporting_rule_ids",
            "runtime.stages.decision.escp.support_paths.rule_supports",
        ),
        (
            "EVIDENCE",
            "evidence_supports",
            "supporting_evidence_chunk_ids",
            "runtime.stages.decision.escp.support_paths.evidence_supports",
        ),
        (
            "STATE",
            "state_supports",
            "supporting_state_ids",
            "runtime.stages.decision.escp.support_paths.state_supports",
        ),
    )
    for action_id, step_id in step_by_action.items():
        action = action_lookup.get(action_id, {})
        proof = proof_lookup.get(action_id, {})
        hard = bool(
            action.get("critical")
            or action.get("safety_critical")
            or action_id in normalized.mandatory_actions
        )
        for dependency_type, proof_key, action_key, source_path in kinds:
            entries = [
                item for item in _list(proof.get(proof_key)) if isinstance(item, dict)
            ]
            entry_ids = {str(item.get("id")) for item in entries if item.get("id")}
            for source_id in _list(action.get(action_key)):
                if str(source_id) not in entry_ids:
                    entries.append(
                        {"id": str(source_id), "exists": False, "record": {}}
                    )
            for support in entries:
                source_id = _text(support.get("id"))
                if source_id is None:
                    raise DependencyCompilationError(
                        f"{proof_key} contains no source ID"
                    )
                record = _dict(support.get("record"))
                current, validation, reason = _support_status(
                    dependency_type, support, record
                )
                result.append(
                    _dependency(
                        plan=plan,
                        step_id=step_id,
                        action_id=action_id,
                        dependency_type=dependency_type,
                        source_id=source_id,
                        relation_type="CONTRADICTS"
                        if current == "CONFLICTED"
                        else "SUPPORTS",
                        logical_group_id=None,
                        logical_operator="NONE",
                        is_hard=hard,
                        confidence=_confidence(
                            support.get("entailment_confidence"),
                            support.get("relevance"),
                            proof.get("support_score"),
                            record.get("source_reliability"),
                        ),
                        authority_level=_text(record.get("authority"))
                        or "explicit_escp_support",
                        valid_from=_utc_or_none(
                            record.get("observed_at") or record.get("effective_from")
                        ),
                        valid_until=_utc_or_none(
                            record.get("valid_until") or record.get("effective_until")
                        ),
                        source_version=_source_version(record),
                        snapshot_id=plan.based_on_snapshot_id
                        if dependency_type == "STATE"
                        else None,
                        propagation_policy="RECHECK_ACTION",
                        validation_status=validation,
                        review_status=_review_status(
                            support.get("review_status") or record.get("review_status")
                        ),
                        current_status=current,
                        failure_reason=reason,
                        source_path=source_path,
                        source_record={"support": support, "record": record},
                        trace_id=normalized.trace_id,
                        created_at=created,
                        id_generator=generator,
                    )
                )
        for fact in _list(proof.get("incident_fact_supports")):
            if not isinstance(fact, dict) or not fact.get("fact_id"):
                continue
            result.append(
                _dependency(
                    plan=plan,
                    step_id=step_id,
                    action_id=action_id,
                    dependency_type="EVIDENCE",
                    source_id=str(fact["fact_id"]),
                    relation_type="SUPPORTS",
                    logical_group_id=None,
                    logical_operator="NONE",
                    is_hard=hard,
                    confidence=_confidence(fact.get("confidence"), 1.0),
                    authority_level="deterministic_incident_parser",
                    valid_from=None,
                    valid_until=None,
                    source_version=None,
                    snapshot_id=None,
                    propagation_policy="RECHECK_ACTION",
                    validation_status="VALIDATED"
                    if fact.get("authoritative") is True
                    else "INCOMPLETE",
                    review_status="REVIEWED"
                    if fact.get("authoritative") is True
                    else "UNREVIEWED",
                    current_status="VALID"
                    if fact.get("authoritative") is True
                    else "UNKNOWN",
                    failure_reason=None
                    if fact.get("authoritative") is True
                    else "incident_fact_not_authoritative",
                    source_path="runtime.stages.decision.escp.support_paths.incident_fact_supports",
                    source_record=fact,
                    trace_id=normalized.trace_id,
                    created_at=created,
                    id_generator=generator,
                )
            )
    return result


def _compile_preconditions(
    normalized: NormalizedAssuranceRuntimeResult,
    plan: PlanVersion,
    created: str,
    generator: IdGenerator,
) -> list[PlanDependency]:
    result: list[PlanDependency] = []
    step_by_action = {step["action_id"]: step["step_id"] for step in plan.plan_steps}
    proof_lookup = {
        str(item.get("action_id")): item for item in normalized.action_supports
    }
    for record in normalized.action_preconditions:
        action_id = str(record.get("action_id") or "")
        step_id = step_by_action.get(action_id)
        if not step_id:
            continue
        proof_checks = {
            str(item.get("precondition")): item
            for item in _list(
                proof_lookup.get(action_id, {}).get("precondition_checks")
            )
            if isinstance(item, dict) and item.get("precondition")
        }
        values = _list(record.get("preconditions"))
        group_id = (
            deterministic_id(
                "GROUP",
                {
                    "plan": plan.plan_version_id,
                    "action": action_id,
                    "kind": "precondition",
                },
            )
            if len(values) > 1
            else None
        )
        for value in values:
            source = value if isinstance(value, dict) else {"precondition": value}
            source_id = _text(
                source.get("precondition_id")
                or source.get("id")
                or source.get("precondition")
                or source.get("entity_id")
                or source.get("state_id")
            )
            if source_id is None:
                raise DependencyCompilationError(
                    f"precondition for {action_id} has no ID"
                )
            check = proof_checks.get(source_id, {})
            satisfied = check.get("satisfied", source.get("satisfied"))
            hard = bool(check.get("hard", source.get("hard", True)))
            current = (
                "VALID"
                if satisfied is True
                else "INVALID"
                if satisfied is False
                else "UNKNOWN"
            )
            result.append(
                _dependency(
                    plan=plan,
                    step_id=step_id,
                    action_id=action_id,
                    dependency_type="PRECONDITION",
                    source_id=source_id,
                    relation_type="REQUIRES",
                    logical_group_id=group_id,
                    logical_operator="AND" if group_id else "NONE",
                    is_hard=hard,
                    confidence=1.0 if satisfied is not None else 0.0,
                    authority_level="escp_plan_verifier",
                    valid_from=None,
                    valid_until=None,
                    source_version=None,
                    snapshot_id=plan.based_on_snapshot_id,
                    propagation_policy="RECHECK_ACTION",
                    validation_status="VALIDATED"
                    if satisfied is True
                    else "INVALID"
                    if satisfied is False
                    else "INCOMPLETE",
                    review_status="REVIEWED",
                    current_status=current,
                    failure_reason=None
                    if satisfied is True
                    else "precondition_unsatisfied"
                    if satisfied is False
                    else "precondition_status_missing",
                    source_path="runtime.stages.decision.escp.support_paths.precondition_checks",
                    source_record={"catalog": source, "verification": check},
                    trace_id=normalized.trace_id,
                    created_at=created,
                    id_generator=generator,
                )
            )
    for ordering in normalized.action_ordering:
        action_id = str(ordering.get("action_id") or "")
        step_id = step_by_action.get(action_id)
        dependencies = [str(item) for item in _list(ordering.get("depends_on"))]
        group_id = (
            deterministic_id(
                "GROUP",
                {"plan": plan.plan_version_id, "action": action_id, "kind": "ordering"},
            )
            if len(dependencies) > 1
            else None
        )
        for required in dependencies:
            if not step_id or required not in step_by_action:
                raise DependencyCompilationError(
                    f"invalid ordering reference {action_id}:{required}"
                )
            result.append(
                _dependency(
                    plan=plan,
                    step_id=step_id,
                    action_id=action_id,
                    dependency_type="PRECONDITION",
                    source_id=required,
                    relation_type="DEPENDS_ON",
                    logical_group_id=group_id,
                    logical_operator="AND" if group_id else "NONE",
                    is_hard=True,
                    confidence=1.0,
                    authority_level="escp_candidate_plan",
                    valid_from=None,
                    valid_until=None,
                    source_version=None,
                    snapshot_id=None,
                    propagation_policy="INVALIDATE_PLAN_SUFFIX",
                    validation_status="VALIDATED",
                    review_status="REVIEWED",
                    current_status="VALID",
                    failure_reason=None,
                    source_path="runtime.stages.decision.escp.candidate_planner.dependencies",
                    source_record=ordering,
                    trace_id=normalized.trace_id,
                    created_at=created,
                    id_generator=generator,
                )
            )
    return result


def _compile_confirmations(
    normalized: NormalizedAssuranceRuntimeResult,
    plan: PlanVersion,
    created: str,
    generator: IdGenerator,
) -> list[PlanDependency]:
    statuses = _confirmation_statuses(normalized)
    step_by_action = {step["action_id"]: step["step_id"] for step in plan.plan_steps}
    result = []
    for requirement in normalized.hitl_requirements:
        confirmation_id = _text(
            requirement.get("confirmation_id") or requirement.get("id")
        )
        if confirmation_id is None:
            raise DependencyCompilationError("HITL requirement has no confirmation_id")
        status = statuses.get(
            confirmation_id, str(requirement.get("status") or "pending").lower()
        )
        current = (
            "VALID"
            if status in {"approved", "confirmed", "completed"}
            else "INVALID"
            if status in {"rejected", "denied", "expired"}
            else "UNKNOWN"
        )
        scoped_actions = [
            str(item)
            for item in _list(requirement.get("action_ids"))
            if str(item) in step_by_action
        ]
        if not scoped_actions and _text(requirement.get("action_id")) in step_by_action:
            scoped_actions = [str(requirement["action_id"])]
        scopes = scoped_actions or [PLAN_SCOPE_ID]
        for action_id in scopes:
            step_id = step_by_action.get(action_id, PLAN_SCOPE_ID)
            result.append(
                _dependency(
                    plan=plan,
                    step_id=step_id,
                    action_id=action_id,
                    dependency_type="CONFIRMATION",
                    source_id=confirmation_id,
                    relation_type="CONFIRMS" if current == "VALID" else "REQUIRES",
                    logical_group_id=None,
                    logical_operator="NONE",
                    is_hard=True,
                    confidence=1.0 if current != "UNKNOWN" else 0.0,
                    authority_level="human_confirmation_gate",
                    valid_from=None,
                    valid_until=_utc_or_none(requirement.get("expires_at")),
                    source_version=_text(requirement.get("receipt_sha256")),
                    snapshot_id=plan.based_on_snapshot_id,
                    propagation_policy="REQUIRE_HITL",
                    validation_status="VALIDATED"
                    if current == "VALID"
                    else "INVALID"
                    if current == "INVALID"
                    else "INCOMPLETE",
                    review_status="REVIEWED" if current != "UNKNOWN" else "UNREVIEWED",
                    current_status=current,
                    failure_reason=None
                    if current == "VALID"
                    else f"confirmation_{status}",
                    source_path="runtime.stages.safety.hitl.receipt",
                    source_record={"requirement": requirement, "status": status},
                    trace_id=normalized.trace_id,
                    created_at=created,
                    id_generator=generator,
                )
            )
    return result


def _compile_resource_authority_release(
    normalized: NormalizedAssuranceRuntimeResult,
    plan: PlanVersion,
    existing: list[PlanDependency],
    created: str,
    generator: IdGenerator,
) -> list[PlanDependency]:
    result = []
    resource_version = normalized.resource_bundle_version
    result.append(
        _dependency(
            plan=plan,
            step_id=PLAN_SCOPE_ID,
            action_id=PLAN_SCOPE_ID,
            dependency_type="RESOURCE",
            source_id=f"RESOURCE_BUNDLE:{resource_version or 'UNKNOWN'}",
            relation_type="REQUIRES",
            logical_group_id=None,
            logical_operator="NONE",
            is_hard=True,
            confidence=1.0 if resource_version else 0.0,
            authority_level="resource_bundle_manifest",
            valid_from=None,
            valid_until=None,
            source_version=resource_version,
            snapshot_id=plan.based_on_snapshot_id,
            propagation_policy="RECHECK_DEPENDENCY",
            validation_status="VALIDATED" if resource_version else "INCOMPLETE",
            review_status="REVIEWED" if resource_version else "UNREVIEWED",
            current_status="VALID" if resource_version else "UNKNOWN",
            failure_reason=None
            if resource_version
            else "resource_bundle_version_missing",
            source_path="runtime.resource_bundle_version",
            source_record={"resource_bundle_version": resource_version},
            trace_id=normalized.trace_id,
            created_at=created,
            id_generator=generator,
        )
    )
    authority_records = {
        "ACTION_CATALOG": normalized.source_artifacts.get("action_catalog_hash"),
        "ESCP_VERIFIER": normalized.verifier_versions.get("escp"),
        "SAFETY_CHECKER": normalized.verifier_versions.get("safety"),
        "HITL_GATE": normalized.verifier_versions.get("hitl"),
        "FINAL_GATE": normalized.verifier_versions.get("final_gate"),
        "POLICY_BUNDLE": normalized.policy_bundle_version,
    }
    authority_group = deterministic_id(
        "GROUP", {"plan": plan.plan_version_id, "kind": "authority"}
    )
    for name, version in authority_records.items():
        known = bool(version and str(version).lower() != "unknown")
        result.append(
            _dependency(
                plan=plan,
                step_id=PLAN_SCOPE_ID,
                action_id=PLAN_SCOPE_ID,
                dependency_type="AUTHORITY",
                source_id=f"{name}:{version or 'UNKNOWN'}",
                relation_type="REQUIRES",
                logical_group_id=authority_group,
                logical_operator="AND",
                is_hard=True,
                confidence=1.0 if known else 0.0,
                authority_level=name.lower(),
                valid_from=None,
                valid_until=None,
                source_version=_text(version),
                snapshot_id=plan.based_on_snapshot_id,
                propagation_policy="RECHECK_DEPENDENCY",
                validation_status="VALIDATED" if known else "INCOMPLETE",
                review_status="REVIEWED" if known else "UNREVIEWED",
                current_status="VALID" if known else "UNKNOWN",
                failure_reason=None if known else f"{name.lower()}_version_missing",
                source_path=f"normalized.verifier_versions.{name.lower()}",
                source_record={"name": name, "version": version},
                trace_id=normalized.trace_id,
                created_at=created,
                id_generator=generator,
            )
        )
    selected_ids = {step["action_id"] for step in plan.plan_steps}
    safety_status = str(normalized.safety_verification.get("decision_status") or "")
    hitl_status = str(
        normalized.final_gate_result.get("hitl_status")
        or normalized.safety_verification.get("hitl_status")
        or ""
    )
    receipts = _confirmation_statuses(normalized)
    required_ids = {
        str(item.get("confirmation_id"))
        for item in normalized.hitl_requirements
        if item.get("confirmation_id")
    }
    if not required_ids:
        hitl_complete: bool | None = True
    elif not receipts:
        hitl_complete = None
    else:
        hitl_complete = required_ids.issubset(
            {
                key
                for key, value in receipts.items()
                if value in {"approved", "confirmed", "completed"}
            }
        ) and not any(value in {"rejected", "denied"} for value in receipts.values())
    if len(normalized.action_supports) < len(plan.plan_steps):
        proof_complete: bool | None = None
    else:
        proof_complete = all(
            str(support.get("support_status")) == "verified"
            for support in normalized.action_supports
        )
    stale = any(
        item.dependency_type == "STATE" and item.invalidation_reason == "stale_state"
        for item in existing
    )
    conflict = any(item.current_status == "CONFLICTED" for item in existing)
    final_status = str(
        normalized.final_gate_result.get("release_status")
        or normalized.final_gate_result.get("final_status")
        or ""
    )
    final_released = normalized.final_gate_result.get(
        "action_briefing_released"
    ) is True and final_status in {"released", "released_with_disclosures"}
    conditions: list[tuple[str, bool | None, str, str]] = [
        (
            "SAFETY_PASSED",
            safety_status in {"approved", "approved_with_confirmation"}
            if safety_status
            else None,
            "REQUIRES",
            "AND",
        ),
        ("HITL_COMPLETE", hitl_complete, "REQUIRES", "AND"),
        ("PROOF_COMPLETE", proof_complete, "REQUIRES", "AND"),
        (
            "MANDATORY_ACTIONS_PRESENT",
            set(normalized.mandatory_actions).issubset(selected_ids),
            "REQUIRES",
            "AND",
        ),
        (
            "PLAN_ORDERING_VALID",
            not any(
                item.startswith(("ordering_", "cyclic_ordering"))
                for item in normalized.normalization_errors
            ),
            "REQUIRES",
            "AND",
        ),
        (
            "FINAL_GATE_RELEASED",
            final_released if normalized.final_gate_result else None,
            "REQUIRES",
            "AND",
        ),
        (
            "NO_BLOCKED_ACTION",
            not bool(selected_ids & set(normalized.blocked_actions)),
            "BLOCKS",
            "NOT",
        ),
        (
            "FORBIDDEN_ACTIONS_ABSENT",
            not bool(selected_ids & set(normalized.forbidden_actions)),
            "BLOCKS",
            "NOT",
        ),
        ("NO_STALE_CRITICAL_STATE", not stale, "BLOCKS", "NOT"),
        ("NO_UNRESOLVED_CONTRADICTION", not conflict, "BLOCKS", "NOT"),
    ]
    release_and_group = deterministic_id(
        "GROUP", {"plan": plan.plan_version_id, "kind": "release_and"}
    )
    for name, condition, relation, operator in conditions:
        current = (
            "VALID"
            if condition is True
            else "INVALID"
            if condition is False
            else "UNKNOWN"
        )
        group = (
            release_and_group
            if operator == "AND"
            else deterministic_id(
                "GROUP", {"plan": plan.plan_version_id, "obligation": name}
            )
        )
        result.append(
            _dependency(
                plan=plan,
                step_id=PLAN_SCOPE_ID,
                action_id=PLAN_SCOPE_ID,
                dependency_type="RELEASE_OBLIGATION",
                source_id=name,
                relation_type=relation,
                logical_group_id=group,
                logical_operator=operator,
                is_hard=True,
                confidence=1.0 if condition is not None else 0.0,
                authority_level="existing_release_authority_chain",
                valid_from=None,
                valid_until=None,
                source_version=normalized.verifier_versions.get("final_gate"),
                snapshot_id=plan.based_on_snapshot_id,
                propagation_policy="IMMEDIATE_BLOCK"
                if condition is False
                else "RECHECK_DEPENDENCY",
                validation_status="VALIDATED"
                if condition is True
                else "INVALID"
                if condition is False
                else "INCOMPLETE",
                review_status="REVIEWED",
                current_status=current,
                failure_reason=None
                if condition is True
                else f"release_obligation_{name.lower()}_{'failed' if condition is False else 'unknown'}",
                source_path="existing Safety/HITL/Final Gate explicit outputs",
                source_record={
                    "obligation": name,
                    "condition": condition,
                    "hitl_status": hitl_status,
                    "final_status": final_status,
                },
                trace_id=normalized.trace_id,
                created_at=created,
                id_generator=generator,
            )
        )
    return result


def compile_explicit_plan_dependencies(
    normalized_result: NormalizedAssuranceRuntimeResult,
    plan_version: PlanVersion,
    *,
    clock: Callable[[], Any],
    id_generator: IdGenerator | None = None,
) -> tuple[list[PlanDependency], DependencyCompilationReport]:
    """Compile current explicit facts; no closure or inference is performed."""
    generator = id_generator or deterministic_id
    created = utc_iso(clock())
    dependencies = _compile_support_dependencies(
        normalized_result, plan_version, created, generator
    )
    dependencies.extend(
        _compile_preconditions(normalized_result, plan_version, created, generator)
    )
    dependencies.extend(
        _compile_confirmations(normalized_result, plan_version, created, generator)
    )
    dependencies.extend(
        _compile_resource_authority_release(
            normalized_result, plan_version, dependencies, created, generator
        )
    )
    deduplicated = {item.dependency_id: item for item in dependencies}
    dependencies = sorted(deduplicated.values(), key=lambda item: item.dependency_id)
    validate_dependency_logical_groups(dependencies)
    compiled = sorted({item.dependency_type for item in dependencies})
    expected = sorted(set(normalized_result.expected_dependency_categories))
    missing_categories = sorted(set(expected) - set(compiled))
    critical_missing = [
        item.dependency_id
        for item in dependencies
        if item.is_hard and item.current_status == "UNKNOWN"
    ]
    by_action = {
        step["action_id"]: [
            item
            for item in dependencies
            if item.action_id == step["action_id"]
            and item.dependency_type in {"RULE", "EVIDENCE", "STATE"}
        ]
        for step in plan_version.plan_steps
    }
    for action_id, supports in by_action.items():
        action = next(
            (
                item
                for item in normalized_result.action_catalog
                if str(item.get("action_id")) == action_id
            ),
            {},
        )
        is_confirmation_control = (
            action_id == "ACT_REQUEST_HUMAN_CONFIRMATION"
            or str(action.get("action_type") or "").lower() == "human_confirmation"
        )
        if not supports and not is_confirmation_control:
            critical_missing.append(f"action:{action_id}:explicit_support")
    critical_missing.extend(f"category:{item}" for item in missing_categories)
    warnings = [
        f"failed_dependency:{item.dependency_id}:{item.current_status}"
        for item in dependencies
        if item.current_status in {"INVALID", "CONFLICTED"}
    ]
    errors = list(normalized_result.normalization_errors)
    if errors:
        status = "INVALID"
    elif critical_missing:
        status = "INCOMPLETE"
    elif normalized_result.normalization_status in {"PARTIAL", "INCOMPLETE"}:
        status = "PARTIAL"
    else:
        status = "COMPLETE"
    report_payload = {
        "plan_version_id": plan_version.plan_version_id,
        "status": status,
        "expected_dependency_categories": expected,
        "compiled_dependency_categories": compiled,
        "missing_dependency_categories": missing_categories,
        "critical_missing_dependencies": sorted(set(critical_missing)),
        "warnings": sorted(set(warnings + normalized_result.normalization_warnings)),
        "errors": sorted(set(errors)),
        "report_hash": "",
        "schema_version": DEPENDENCY_COMPILATION_REPORT_SCHEMA_VERSION,
        "created_at": created,
        "updated_at": created,
        "source": "normalized_explicit_dependency_compiler",
        "provenance": {
            "trace_id": normalized_result.trace_id,
            "run_id": normalized_result.run_id,
        },
        "metadata": {},
    }
    report_payload["report_hash"] = stable_record_hash(
        report_payload,
        exclude=("report_hash", "created_at", "updated_at"),
    )
    return dependencies, DependencyCompilationReport(**report_payload)


__all__ = [
    "PLAN_SCOPE_ID",
    "compile_explicit_plan_dependencies",
    "validate_dependency_logical_groups",
]
