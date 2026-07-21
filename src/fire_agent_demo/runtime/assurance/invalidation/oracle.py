"""Independent full assurance re-verification oracle for differential tests."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from ..contracts import (
    AssuranceCertificate,
    CertificateDependency,
    PlanDependency,
    PlanVersion,
)
from ..contracts.common import stable_hash
from ..dependency.contracts import DependencyCompletenessReport
from ..graph import (
    ACTAHGraph,
    LogicalOperator,
    ThresholdOperator,
)
from .contracts import AssuranceChangeEvent
from .enums import AssuranceChangeEventType, CertificateDisposition


@dataclass(frozen=True, slots=True)
class FullVerificationResult:
    invalid_dependency_ids: tuple[str, ...]
    unknown_dependency_ids: tuple[str, ...]
    conflicted_dependency_ids: tuple[str, ...]
    critical_dependency_ids: tuple[str, ...]
    hard_block_dependency_ids: tuple[str, ...]
    affected_action_ids: tuple[str, ...]
    affected_plan_step_ids: tuple[str, ...]
    certificate_dispositions: dict[str, str]
    release_eligibility: bool
    hard_block_detected: bool
    theorem_preconditions_satisfied: bool
    result_hash: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _new_status(event: AssuranceChangeEvent) -> str:
    if event.event_type == AssuranceChangeEventType.STATE_CHANGED.value:
        return event.new_status or "UNKNOWN"
    if event.event_type in {
        AssuranceChangeEventType.STATE_EXPIRED.value,
        AssuranceChangeEventType.RESOURCE_VERSION_CHANGED.value,
    }:
        return "UNKNOWN"
    if event.event_type in {
        AssuranceChangeEventType.SENSOR_CONFLICT.value,
        AssuranceChangeEventType.EVIDENCE_CONTRADICTED.value,
    }:
        return event.new_status or "CONFLICTED"
    return "INVALID"


def _degrade(current: str, proposed: str) -> str:
    if current == "INVALID" or proposed == "VALID":
        return current
    if proposed == "INVALID":
        return proposed
    if current == "CONFLICTED" or proposed == "CONFLICTED":
        return "CONFLICTED"
    if current == "UNKNOWN":
        return current
    return proposed


def _nested(payload: dict[str, Any], field: str) -> Any:
    current: Any = payload
    for part in field.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def _compare_threshold(operator: ThresholdOperator, actual: Any, expected: Any) -> bool:
    if operator is ThresholdOperator.GT:
        return actual > expected
    if operator in {ThresholdOperator.GTE, ThresholdOperator.CONFIDENCE_GTE}:
        return actual >= expected
    if operator in {ThresholdOperator.LTE, ThresholdOperator.FRESHNESS_LTE}:
        return actual <= expected
    if operator is ThresholdOperator.LT:
        return actual < expected
    if operator is ThresholdOperator.EQ:
        return actual == expected
    if operator is ThresholdOperator.NEQ:
        return actual != expected
    if operator is ThresholdOperator.IN:
        return actual in expected
    if operator is ThresholdOperator.NOT_IN:
        return actual not in expected
    if operator is ThresholdOperator.COUNT_GTE:
        return actual >= expected
    raise ValueError(operator)


def _full_logical_status(
    *,
    graph: ACTAHGraph,
    edge,
    node_overrides: dict[str, str],
    event: AssuranceChangeEvent,
) -> str:
    statuses = [
        node_overrides.get(node_id, graph.node_map[node_id].status.value)
        for node_id in edge.source_node_ids
    ]
    if edge.logical_operator is LogicalOperator.OR:
        if "VALID" in statuses:
            return "VALID"
        if "CONFLICTED" in statuses:
            return "CONFLICTED"
        if "UNKNOWN" in statuses:
            return "UNKNOWN"
        return "INVALID"
    if edge.logical_operator is LogicalOperator.NOT:
        if "INVALID" in statuses:
            return "INVALID"
        if "CONFLICTED" in statuses:
            return "CONFLICTED"
        if "UNKNOWN" in statuses:
            return "UNKNOWN"
        return "VALID"
    if edge.logical_operator is LogicalOperator.AND:
        if not edge.is_hard:
            return "UNKNOWN"
        if "INVALID" in statuses:
            return "INVALID"
        if "CONFLICTED" in statuses:
            return "CONFLICTED"
        if "UNKNOWN" in statuses:
            return "UNKNOWN"
        return "VALID"
    if edge.logical_operator is not LogicalOperator.THRESHOLD:
        return statuses[0] if statuses else "UNKNOWN"
    if "CONFLICTED" in statuses:
        return "CONFLICTED"
    if "UNKNOWN" in statuses or "INVALID" in statuses:
        return "UNKNOWN"
    spec = edge.threshold_spec
    if spec is None:
        return "UNKNOWN"
    values = []
    units = set()
    for node_id in edge.source_node_ids:
        node = graph.node_map[node_id]
        value = event.payload.get("new_value")
        if value is None:
            value = _nested(node.payload, spec.field)
        if value is None and spec.operator is ThresholdOperator.CONFIDENCE_GTE:
            value = node.confidence
        if value is not None:
            values.append(value)
        if node.payload.get("unit") is not None:
            units.add(str(node.payload["unit"]))
    if spec.unit is not None and units and units != {spec.unit}:
        return "UNKNOWN"
    if not values:
        return "UNKNOWN"
    if spec.operator is ThresholdOperator.COUNT_GTE or spec.aggregation == "COUNT":
        actual = len(values)
    elif spec.aggregation == "MIN":
        actual = min(values)
    elif spec.aggregation == "MAX":
        actual = max(values)
    elif spec.aggregation == "AVERAGE":
        actual = sum(values) / len(values)
    elif spec.aggregation == "ALL":
        actual = all(values)
    elif spec.aggregation == "ANY":
        actual = any(values)
    else:
        actual = values[0]
    try:
        return (
            "VALID"
            if _compare_threshold(spec.operator, actual, spec.expected_value)
            else "INVALID"
        )
    except (TypeError, ValueError):
        return "UNKNOWN"


def run_full_assurance_reverification(
    *,
    event: AssuranceChangeEvent,
    graph: ACTAHGraph,
    plan_version: PlanVersion,
    dependencies: Sequence[PlanDependency],
    certificates: Sequence[AssuranceCertificate],
    certificate_dependencies: Sequence[CertificateDependency],
    completeness_report: DependencyCompletenessReport,
    at_time: Any,
) -> FullVerificationResult:
    """Recompute all frozen dependency/certificate verdicts without incremental output."""
    statuses = {item.dependency_id: item.current_status for item in dependencies}
    matched = set()
    for dependency in dependencies:
        subject_match = dependency.dependency_source_id == event.subject_id or (
            f"{dependency.dependency_type}:{dependency.dependency_source_id}"
            == event.subject_id
        )
        version_match = (
            not event.subject_version_before
            or not dependency.source_version
            or dependency.source_version == event.subject_version_before
        )
        snapshot_match = (
            not event.snapshot_id_before
            or not dependency.snapshot_id
            or dependency.snapshot_id == event.snapshot_id_before
        )
        event_field = event.payload.get("field")
        dependency_field = dependency.metadata.get("state_field")
        field_match = (
            not event_field or not dependency_field or event_field == dependency_field
        )
        if subject_match and version_match and snapshot_match and field_match:
            matched.add(dependency.dependency_id)
            statuses[dependency.dependency_id] = _degrade(
                statuses[dependency.dependency_id], _new_status(event)
            )

    node_overrides = {}
    for node in graph.nodes:
        dependency_id = node.payload.get("dependency_id")
        if dependency_id in matched:
            node_overrides[node.node_id] = statuses[str(dependency_id)]
    suppressed = set()
    for edge in graph.hyperedges:
        group_members = matched & set(edge.source_record_ids)
        if not group_members or edge.logical_operator is LogicalOperator.NONE:
            continue
        evaluation_status = _full_logical_status(
            graph=graph,
            edge=edge,
            node_overrides=node_overrides,
            event=event,
        )
        if edge.logical_operator is LogicalOperator.OR and evaluation_status == "VALID":
            suppressed.update(group_members)
    effective = {
        dependency_id for dependency_id in matched if statuses[dependency_id] != "VALID"
    } - suppressed
    dependency_map = {item.dependency_id: item for item in dependencies}
    actions = {
        dependency_map[item].action_id
        for item in effective
        if dependency_map[item].action_id != "PLAN_SCOPE" and statuses[item] != "VALID"
    }
    steps = {
        str(step["step_id"])
        for step in plan_version.plan_steps
        if str(step["action_id"]) in actions
    }
    children: dict[str, set[str]] = {}
    for step in plan_version.plan_steps:
        for field in ("predecessor_step_ids", "dependency_step_ids"):
            for parent in step.get(field, []):
                children.setdefault(str(parent), set()).add(str(step["step_id"]))
    queue = sorted(steps)
    while queue:
        current = queue.pop(0)
        for child in sorted(children.get(current, ())):
            if child not in steps:
                steps.add(child)
                queue.append(child)
    critical_dependencies = {
        item
        for item in matched
        if statuses[item] != "VALID"
        if dependency_map[item].is_hard
        or dependency_map[item].criticality.upper() in {"CRITICAL", "HIGH"}
    }
    hard_block_dependencies = {
        item
        for item in effective
        if statuses[item] == "INVALID"
        and (
            event.event_type == "HARD_BLOCK_ACTIVATED"
            or (
                dependency_map[item].is_hard
                and dependency_map[item].relation_type in {"BLOCKS", "CONTRADICTS"}
            )
        )
    }
    hard_block = bool(hard_block_dependencies)
    links: dict[str, list[CertificateDependency]] = {}
    for link in certificate_dependencies:
        links.setdefault(link.certificate_id, []).append(link)
    dispositions = {}
    for certificate in certificates:
        if certificate.revoked_at:
            disposition = CertificateDisposition.ALREADY_REVOKED
        elif certificate.verification_status != "VERIFIED":
            disposition = CertificateDisposition.INCOMPLETE
        else:
            relevant = [
                link
                for link in links.get(certificate.certificate_id, [])
                if link.dependency_id in effective
            ]
            invalid = any(
                statuses[item.dependency_id] == "INVALID" and item.is_critical
                for item in relevant
            )
            uncertain = any(
                statuses[item.dependency_id] in {"UNKNOWN", "CONFLICTED"}
                for item in relevant
            )
            action_impacted = certificate.action_id in actions
            if (
                hard_block
                or invalid
                or action_impacted
                and any(statuses[item] == "INVALID" for item in effective)
            ):
                disposition = CertificateDisposition.REVOKE
            elif (
                uncertain
                or action_impacted
                or not completeness_report.dependency_completeness_assumption_satisfied
            ):
                disposition = CertificateDisposition.RECHECK_REQUIRED
            elif certificate.certificate_type == "PLAN" and actions:
                disposition = (
                    CertificateDisposition.REVOKE
                    if any(statuses[item] == "INVALID" for item in effective)
                    else CertificateDisposition.RECHECK_REQUIRED
                )
            else:
                disposition = CertificateDisposition.PRESERVE
        dispositions[certificate.certificate_id] = disposition.value
    plan_certificates = {
        item.certificate_id for item in certificates if item.certificate_type == "PLAN"
    }
    release_before = any(
        item.certificate_id in plan_certificates
        and item.release_eligibility == "ELIGIBLE"
        and not item.revoked_at
        for item in certificates
    )
    release = bool(
        release_before
        and completeness_report.dependency_completeness_assumption_satisfied
        and not hard_block
        and all(
            dispositions[item] == CertificateDisposition.PRESERVE.value
            for item in plan_certificates
        )
    )
    body = {
        "invalid_dependency_ids": tuple(
            sorted(key for key in matched if statuses[key] == "INVALID")
        ),
        "unknown_dependency_ids": tuple(
            sorted(key for key in matched if statuses[key] == "UNKNOWN")
        ),
        "conflicted_dependency_ids": tuple(
            sorted(key for key in matched if statuses[key] == "CONFLICTED")
        ),
        "critical_dependency_ids": tuple(sorted(critical_dependencies)),
        "hard_block_dependency_ids": tuple(sorted(hard_block_dependencies)),
        "affected_action_ids": tuple(sorted(actions)),
        "affected_plan_step_ids": tuple(sorted(steps)),
        "certificate_dispositions": dict(sorted(dispositions.items())),
        "release_eligibility": release,
        "hard_block_detected": hard_block,
        "theorem_preconditions_satisfied": completeness_report.dependency_completeness_assumption_satisfied,
        "result_hash": "",
    }
    body["result_hash"] = stable_hash(
        {key: value for key, value in body.items() if key != "result_hash"}
    )
    return FullVerificationResult(**body)


__all__ = ["FullVerificationResult", "run_full_assurance_reverification"]
