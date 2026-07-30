"""Non-invasive adapters for the Prompt 2 persistence closure.

The functions in this module deliberately map only relationships already explicit
in an existing result.  They do not compile dependencies, call an LLM, or make a
safety/release decision.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Iterable, Mapping

from ..contracts import (
    ASSURANCE_CERTIFICATE_SCHEMA_VERSION,
    CERTIFICATE_DEPENDENCY_SCHEMA_VERSION,
    DEPENDENCY_SCHEMA_VERSION,
    PLAN_VERSION_SCHEMA_VERSION,
    STATE_DELTA_SCHEMA_VERSION,
    STATE_EVENT_SCHEMA_VERSION,
    STATE_SNAPSHOT_SCHEMA_VERSION,
    AssuranceCertificate,
    CertificateDependency,
    PlanDependency,
    PlanVersion,
    StateDelta,
    StateEvent,
    StateSnapshot,
    stable_hash,
    utc_iso,
)
from ..contracts.common import stable_record_hash


def _text(value: Any) -> str | None:
    return str(value).strip() if value is not None and str(value).strip() else None


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, (list, tuple)) else []


def _record_hash(payload: dict[str, Any], exclude: Iterable[str]) -> str:
    return stable_record_hash(payload, exclude=exclude)


def _id(prefix: str, value: Any) -> str:
    return f"{prefix}_{stable_hash(value)[:24].upper()}"


def _normalise_state_entities(
    current_state: Mapping[str, Any],
) -> dict[str, dict[str, Any]]:
    """Accept the runtime's sectioned state or a direct entity mapping."""
    sections = {"routes", "sensors", "equipment", "resources", "occupancy"}
    entities: dict[str, dict[str, Any]] = {}
    if sections.intersection(current_state):
        for section in sorted(sections):
            values = current_state.get(section)
            if isinstance(values, Mapping):
                iterable = values.items()
            elif isinstance(values, list):
                iterable = (
                    (item.get("entity_id"), item)
                    for item in values
                    if isinstance(item, Mapping)
                )
            else:
                iterable = ()
            for entity_id, value in iterable:
                if entity_id is not None:
                    entities[str(entity_id)] = deepcopy(
                        dict(value) if isinstance(value, Mapping) else {"value": value}
                    )
    else:
        for entity_id, value in current_state.items():
            if isinstance(value, Mapping):
                entities[str(entity_id)] = deepcopy(dict(value))
    return {key: entities[key] for key in sorted(entities)}


def build_state_snapshot_from_current_state(
    current_state: Mapping[str, Any],
    *,
    scene_id: str,
    incident_id: str,
    snapshot_version: int,
    captured_at: Any,
    source_event_ids: Iterable[str] = (),
    source_versions: Mapping[str, str] | None = None,
    completeness_status: str = "COMPLETE",
    confidence_summary: Mapping[str, Any] | None = None,
    conflict_summary: Mapping[str, Any] | None = None,
    freshness_summary: Mapping[str, Any] | None = None,
    snapshot_id: str | None = None,
    source: str = "runtime_assurance_adapter",
    provenance: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> StateSnapshot:
    captured = utc_iso(captured_at)
    entity_states = _normalise_state_entities(current_state)
    ids = sorted({str(item) for item in source_event_ids})
    versions = {
        str(key): str(value) for key, value in sorted((source_versions or {}).items())
    }
    common = {
        "scene_id": scene_id,
        "incident_id": incident_id,
        "snapshot_version": snapshot_version,
        "captured_at": captured,
        "source_event_ids": ids,
        "entity_states": entity_states,
        "source_versions": versions,
        "completeness_status": completeness_status,
        "confidence_summary": deepcopy(dict(confidence_summary or {})),
        "conflict_summary": deepcopy(dict(conflict_summary or {})),
        "freshness_summary": deepcopy(dict(freshness_summary or {})),
        "schema_version": STATE_SNAPSHOT_SCHEMA_VERSION,
    }
    created = captured
    content_hash = _record_hash(
        {**common, "snapshot_hash": ""}, exclude=("snapshot_hash",)
    )
    resolved_id = snapshot_id or _id("SNP", {**common, "snapshot_hash": content_hash})
    payload = {
        "snapshot_id": resolved_id,
        **common,
        "snapshot_hash": content_hash,
        "created_at": created,
        "updated_at": created,
        "source": source,
        "provenance": deepcopy(
            dict(provenance or {"adapter": "explicit_state_mapping"})
        ),
        "metadata": deepcopy(dict(metadata or {})),
    }
    payload["snapshot_hash"] = _record_hash(
        payload, exclude=("snapshot_hash", "created_at", "updated_at")
    )
    return StateSnapshot(**payload)


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key in sorted(value):
            child = f"{prefix}.{key}" if prefix else str(key)
            result.update(_flatten(value[key], child))
        return result
    return {prefix: value}


def build_state_delta(
    previous: StateSnapshot,
    current: StateSnapshot,
    *,
    trigger_event_ids: Iterable[str] = (),
    detected_at: Any,
    delta_id: str | None = None,
    source: str = "runtime_assurance_adapter",
    provenance: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> StateDelta:
    if (previous.scene_id, previous.incident_id) != (
        current.scene_id,
        current.incident_id,
    ):
        raise ValueError("state delta snapshots must share scene and incident")
    before = previous.entity_states
    after = current.entity_states
    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    changed: dict[str, list[str]] = {}
    for entity_id in sorted(set(before) & set(after)):
        left, right = _flatten(before[entity_id]), _flatten(after[entity_id])
        fields = sorted(
            key for key in set(left) | set(right) if left.get(key) != right.get(key)
        )
        if fields:
            changed[entity_id] = fields
    snapshot_fields = {
        "source_versions": (previous.source_versions, current.source_versions),
        "confidence_summary": (previous.confidence_summary, current.confidence_summary),
        "freshness_summary": (previous.freshness_summary, current.freshness_summary),
    }
    snapshot_changes = []
    for field_name, (left_value, right_value) in snapshot_fields.items():
        left, right = _flatten(left_value), _flatten(right_value)
        snapshot_changes.extend(
            f"{field_name}.{key}"
            for key in sorted(set(left) | set(right))
            if left.get(key) != right.get(key)
        )
    if snapshot_changes:
        changed["__snapshot__"] = sorted(set(snapshot_changes))
    changed_entities = sorted(set(changed) | set(added) | set(removed))
    detected = utc_iso(detected_at)
    body = {
        "scene_id": previous.scene_id,
        "incident_id": previous.incident_id,
        "from_snapshot_id": previous.snapshot_id,
        "to_snapshot_id": current.snapshot_id,
        "changed_entities": changed_entities,
        "added_entities": added,
        "removed_entities": removed,
        "changed_fields": changed,
        "trigger_event_ids": sorted({str(item) for item in trigger_event_ids}),
        "schema_version": STATE_DELTA_SCHEMA_VERSION,
    }
    delta_hash = _record_hash(body, exclude=())
    payload = {
        "delta_id": delta_id or _id("DELTA", body),
        **body,
        "detected_at": detected,
        "delta_hash": delta_hash,
        "created_at": detected,
        "updated_at": detected,
        "source": source,
        "provenance": deepcopy(
            dict(provenance or {"adapter": "deterministic_state_diff"})
        ),
        "metadata": deepcopy(dict(metadata or {})),
    }
    payload["delta_hash"] = _record_hash(
        payload,
        exclude=("delta_hash", "delta_id", "detected_at", "created_at", "updated_at"),
    )
    return StateDelta(**payload)


def build_state_event(
    *,
    event_id: str,
    scene_id: str,
    incident_id: str,
    entity_id: str,
    event_type: str,
    previous_state: Mapping[str, Any] | None,
    new_state: Mapping[str, Any] | None,
    observed_at: Any,
    received_at: Any,
    source: str,
    confidence: float,
    source_version: str,
    related_snapshot_id: str | None = None,
    payload: Mapping[str, Any] | None = None,
    provenance: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> StateEvent:
    created = utc_iso(received_at)
    return StateEvent(
        event_id=event_id,
        scene_id=scene_id,
        incident_id=incident_id,
        entity_id=entity_id,
        event_type=event_type,
        previous_state=None
        if previous_state is None
        else deepcopy(dict(previous_state)),
        new_state=None if new_state is None else deepcopy(dict(new_state)),
        payload=deepcopy(dict(payload or {})),
        observed_at=utc_iso(observed_at),
        received_at=created,
        source=source,
        confidence=confidence,
        source_version=source_version,
        related_snapshot_id=related_snapshot_id,
        schema_version=STATE_EVENT_SCHEMA_VERSION,
        created_at=created,
        updated_at=created,
        provenance=deepcopy(dict(provenance or {"adapter": "explicit_state_event"})),
        metadata=deepcopy(dict(metadata or {})),
    )


def _existing_escp(result: Mapping[str, Any]) -> Mapping[str, Any]:
    return _mapping(result.get("escp_result") or result.get("escp") or result)


def _selected_plan(result: Mapping[str, Any]) -> Mapping[str, Any]:
    escp = _existing_escp(result)
    selected_id = _text(escp.get("selected_plan_id"))
    plans = _list(escp.get("candidate_plans"))
    for plan in plans:
        if isinstance(plan, Mapping) and (
            selected_id is None or str(plan.get("plan_id")) == selected_id
        ):
            return plan
    selected = escp.get("selected_plan")
    return _mapping(selected)


def _verification_status(result: Mapping[str, Any]) -> str:
    verification = _mapping(_existing_escp(result).get("verification_result"))
    if verification.get("plan_valid") is True:
        return "VERIFIED"
    if verification.get("plan_valid") is False or verification.get("status") in {
        "INVALID",
        "REJECTED",
    }:
        return "INVALID"
    return "INCOMPLETE"


def build_plan_version_from_existing_result(
    existing_result: Mapping[str, Any],
    *,
    scene_id: str,
    incident_id: str,
    based_on_snapshot_id: str | None = None,
    version_number: int = 1,
    parent_plan_version_id: str | None = None,
    trigger_event_ids: Iterable[str] = (),
    planning_mode: str = "INITIAL",
    created_at: Any,
    plan_id: str | None = None,
    candidate_source: str = "existing_escp",
    agent_brain_trace_id: str | None = None,
    escp_result_id: str | None = None,
    source: str = "runtime_assurance_adapter",
    provenance: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> PlanVersion:
    escp = _existing_escp(existing_result)
    selected = _selected_plan(existing_result)
    selected_id = _text(selected.get("plan_id")) or _text(escp.get("selected_plan_id"))
    action_ids = [
        str(item) for item in _list(selected.get("ordered_action_ids")) if _text(item)
    ]
    if not action_ids:
        action_ids = [
            str(_mapping(item).get("action_id"))
            for item in _list(escp.get("selected_actions"))
            if _text(_mapping(item).get("action_id"))
        ]
    steps = [
        {"step_id": f"STEP_{index + 1}", "action_id": action_id, "ordinal": index}
        for index, action_id in enumerate(action_ids)
    ]
    resolved_plan_id = (
        plan_id
        or selected_id
        or _id(
            "PLAN",
            {"scene_id": scene_id, "incident_id": incident_id, "actions": action_ids},
        )
    )
    created = utc_iso(created_at)
    verification_status = _verification_status(existing_result)
    release_status = (
        "ELIGIBLE"
        if verification_status == "VERIFIED" and escp.get("release_eligible") is True
        else "NOT_ELIGIBLE"
    )
    body = {
        "plan_id": resolved_plan_id,
        "plan_version_id": "",
        "version_number": version_number,
        "parent_plan_version_id": parent_plan_version_id,
        "scene_id": scene_id,
        "incident_id": incident_id,
        "based_on_snapshot_id": based_on_snapshot_id,
        "trigger_event_ids": sorted({str(item) for item in trigger_event_ids}),
        "planning_mode": planning_mode,
        "plan_steps": steps,
        "completed_step_ids": [],
        "candidate_source": candidate_source,
        "agent_brain_trace_id": agent_brain_trace_id,
        "escp_result_id": escp_result_id,
        "verification_status": verification_status,
        "release_status": release_status,
        "real_world_execution_allowed": False,
        "schema_version": PLAN_VERSION_SCHEMA_VERSION,
    }
    version_id = _id(
        "PLANV", {key: value for key, value in body.items() if key != "plan_version_id"}
    )
    payload = {
        **body,
        "plan_version_id": version_id,
        "plan_hash": "",
        "created_at": created,
        "updated_at": created,
        "source": source,
        "provenance": deepcopy(
            dict(provenance or {"adapter": "explicit_escp_mapping"})
        ),
        "metadata": deepcopy(dict(metadata or {})),
    }
    payload["plan_hash"] = _record_hash(
        payload, exclude=("plan_hash", "created_at", "updated_at")
    )
    return PlanVersion(**payload)


def build_plan_dependencies_from_existing_result(
    plan_version: PlanVersion,
    existing_result: Mapping[str, Any],
    *,
    created_at: Any,
    source: str = "runtime_assurance_adapter",
    provenance: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> list[PlanDependency]:
    escp = _existing_escp(existing_result)
    selected = _selected_plan(existing_result)
    dependencies: list[dict[str, Any]] = []
    explicit = _list(selected.get("dependencies"))
    explicit += _list(escp.get("dependencies"))
    explicit += _list(selected.get("depends_on"))
    explicit += _list(selected.get("preconditions"))
    for item in explicit:
        if isinstance(item, Mapping):
            dependencies.append(
                {
                    "type": "PRECONDITION",
                    "relation": "REQUIRES"
                    if item.get("precondition_id") or item.get("precondition")
                    else "DEPENDS_ON",
                    "source_id": item.get("dependency_id")
                    or item.get("precondition_id")
                    or item.get("id")
                    or item.get("precondition")
                    or item.get("action_id"),
                    "step_id": item.get("plan_step_id"),
                    "action_id": item.get("action_id"),
                }
            )
        else:
            dependencies.append(
                {
                    "type": "PRECONDITION",
                    "relation": "REQUIRES",
                    "source_id": item,
                    "step_id": None,
                    "action_id": None,
                }
            )
    for step in plan_version.plan_steps:
        action_id, step_id = step["action_id"], step["step_id"]
        action = next(
            (
                item
                for item in _list(escp.get("selected_actions"))
                if _mapping(item).get("action_id") == action_id
            ),
            {},
        )
        if not isinstance(action, Mapping):
            action = {}
        for precondition in _list(action.get("preconditions")):
            if isinstance(precondition, Mapping):
                source_id = (
                    precondition.get("precondition_id")
                    or precondition.get("id")
                    or precondition.get("name")
                )
            else:
                source_id = precondition
            dependencies.append(
                {
                    "type": "PRECONDITION",
                    "relation": "REQUIRES",
                    "source_id": source_id,
                    "step_id": step_id,
                    "action_id": action_id,
                }
            )
        for key, dependency_type, relation in (
            ("supporting_rule_ids", "RULE", "SUPPORTS"),
            ("supporting_evidence_chunk_ids", "EVIDENCE", "SUPPORTS"),
            ("supporting_state_ids", "STATE", "SUPPORTS"),
            ("confirmation_ids", "CONFIRMATION", "REQUIRES"),
        ):
            for source_id in _list(action.get(key)):
                dependencies.append(
                    {
                        "type": dependency_type,
                        "relation": relation,
                        "source_id": source_id,
                        "step_id": step_id,
                        "action_id": action_id,
                    }
                )
    result: list[PlanDependency] = []
    seen_ids: set[str] = set()
    now = utc_iso(created_at)
    for item in dependencies:
        source_id = _text(item.get("source_id"))
        if source_id is None:
            continue
        body = {
            "plan_id": plan_version.plan_id,
            "plan_version_id": plan_version.plan_version_id,
            "plan_step_id": _text(item.get("step_id"))
            or plan_version.plan_steps[0]["step_id"]
            if plan_version.plan_steps
            else "PLAN_LEVEL",
            "action_id": _text(item.get("action_id"))
            or (
                plan_version.plan_steps[0]["action_id"]
                if plan_version.plan_steps
                else "PLAN_LEVEL"
            ),
            "dependency_type": item["type"],
            "dependency_source_id": source_id,
            "relation_type": item["relation"],
            "logical_group_id": None,
            "logical_operator": "NONE",
            "is_hard": True,
            "criticality": "explicit",
            "confidence": 1.0,
            "authority_level": "existing_result",
            "valid_from": None,
            "valid_until": None,
            "source_version": None,
            "snapshot_id": None,
            "invalidating_event_types": [],
            "propagation_policy": "RECHECK_DEPENDENCY",
            "extraction_method": "explicit_existing_field",
            "validation_status": "VALIDATED",
            "review_status": "UNREVIEWED",
            "current_status": "VALID",
            "invalidation_reason": None,
            "schema_version": DEPENDENCY_SCHEMA_VERSION,
        }
        dep_id = _id("DEP", body)
        if dep_id in seen_ids:
            continue
        seen_ids.add(dep_id)
        result.append(
            PlanDependency(
                dependency_id=dep_id,
                **body,
                created_at=now,
                updated_at=now,
                source=source,
                provenance=deepcopy(dict(provenance or {"mapping": "explicit_only"})),
                metadata={**dict(metadata or {}), "mapping_status": "explicit_only"},
            )
        )
    return result


def build_assurance_certificate_from_existing_verification(
    plan_version: PlanVersion,
    verification: Mapping[str, Any] | None,
    *,
    dependencies: Iterable[PlanDependency] = (),
    safety_result: Mapping[str, Any] | None = None,
    certificate_type: str = "PLAN",
    action_id: str | None = None,
    plan_step_id: str | None = None,
    issued_by: str = "deterministic_safety_assurance_adapter",
    verifier_name: str = "existing_verifier",
    verifier_version: str = "unknown",
    policy_bundle_version: str = "unknown",
    resource_bundle_hash: str = "unknown",
    snapshot_id: str | None = None,
    valid_from: Any,
    valid_until: Any | None = None,
    release_eligibility: str = "NOT_ELIGIBLE",
    source: str = "runtime_assurance_adapter",
    provenance: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> AssuranceCertificate:
    check = _mapping(verification)
    if check.get("plan_valid") is True:
        status = "VERIFIED"
    elif check.get("plan_valid") is False or check.get("status") in {
        "INVALID",
        "REJECTED",
    }:
        status = "INVALID"
    else:
        status = "INCOMPLETE"
    failures = [
        str(item) for item in _list(check.get("failure_reasons")) if _text(item)
    ]
    if status == "INCOMPLETE":
        failures.append(
            "existing verification did not provide an explicit plan_valid result"
        )
    dep_list = list(dependencies)
    dependency_hash = stable_hash(sorted(item.dependency_hash() for item in dep_list))
    proof = {
        "verification": deepcopy(dict(check)),
        "safety_result": deepcopy(dict(safety_result or {})),
        "dependency_ids": [item.dependency_id for item in dep_list],
        "authority": "deterministic_adapter_only",
    }
    start = utc_iso(valid_from)
    eligibility = (
        "ELIGIBLE"
        if status == "VERIFIED" and release_eligibility == "ELIGIBLE"
        else "NOT_ELIGIBLE"
    )
    body = {
        "certificate_type": certificate_type,
        "plan_id": plan_version.plan_id,
        "plan_version_id": plan_version.plan_version_id,
        "action_id": action_id,
        "plan_step_id": plan_step_id,
        "verification_status": status,
        "release_eligibility": eligibility,
        "issued_by": issued_by,
        "verifier_name": verifier_name,
        "verifier_version": verifier_version,
        "policy_bundle_version": policy_bundle_version,
        "resource_bundle_hash": resource_bundle_hash,
        "snapshot_id": snapshot_id,
        "dependency_hash": dependency_hash,
        "proof_payload": proof,
        "failure_reasons": sorted(set(failures)),
        "valid_from": start,
        "valid_until": None if valid_until is None else utc_iso(valid_until),
        "real_world_execution_allowed": False,
        "schema_version": ASSURANCE_CERTIFICATE_SCHEMA_VERSION,
    }
    payload = {
        "certificate_id": _id("CERT", body),
        **body,
        "revoked_at": None,
        "revocation_reason": None,
        "certificate_hash": "",
        "created_at": start,
        "updated_at": start,
        "source": source,
        "provenance": deepcopy(
            dict(provenance or {"adapter": "existing_verification_mapping"})
        ),
        "metadata": deepcopy(dict(metadata or {})),
    }
    payload["certificate_hash"] = _record_hash(
        payload,
        exclude=(
            "certificate_hash",
            "verification_status",
            "release_eligibility",
            "created_at",
            "updated_at",
            "revoked_at",
            "revocation_reason",
        ),
    )
    return AssuranceCertificate(**payload)


def build_certificate_dependencies(
    certificate: AssuranceCertificate,
    dependencies: Iterable[PlanDependency],
    *,
    created_at: Any,
    source: str = "runtime_assurance_adapter",
    provenance: Mapping[str, Any] | None = None,
    metadata: Mapping[str, Any] | None = None,
) -> list[CertificateDependency]:
    now = utc_iso(created_at)
    result = []
    for dependency in dependencies:
        result.append(
            CertificateDependency(
                certificate_dependency_id=_id(
                    "CERTDEP",
                    {
                        "certificate": certificate.certificate_id,
                        "dependency": dependency.dependency_id,
                    },
                ),
                certificate_id=certificate.certificate_id,
                dependency_id=dependency.dependency_id,
                dependency_hash=dependency.dependency_hash(),
                dependency_status_at_issue=dependency.current_status,
                source_version_at_issue=dependency.source_version,
                snapshot_id_at_issue=dependency.snapshot_id,
                is_critical=dependency.is_hard
                or dependency.criticality.lower() in {"critical", "high"},
                schema_version=CERTIFICATE_DEPENDENCY_SCHEMA_VERSION,
                created_at=now,
                updated_at=now,
                source=source,
                provenance=deepcopy(
                    dict(provenance or {"mapping": "explicit_dependency_binding"})
                ),
                metadata=deepcopy(dict(metadata or {})),
            )
        )
    return result


__all__ = [name for name in globals() if name.startswith("build_")]
