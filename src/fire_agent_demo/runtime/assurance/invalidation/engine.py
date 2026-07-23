"""Canonical deterministic worklist invalidation propagation engine."""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from dataclasses import replace
from time import perf_counter
from typing import Any

from ..contracts import (
    AssuranceCertificate,
    CertificateDependency,
    PlanDependency,
    PlanVersion,
)
from ..contracts.common import stable_hash, utc_iso
from ..dependency.contracts import DependencyCompletenessReport
from ..graph import (
    ACTAHGraph,
    ACTAHNodeType,
    LogicalOperator,
)
from .admission import EventAdmissionService
from .config import InvalidationConfig
from .contracts import (
    AssuranceChangeEvent,
    DirectInvalidationResult,
    EventAdmissionResult,
    InvalidationPropagationResult,
    ObjectStatusChange,
    PropagationTraceEntry,
)
from .enums import CertificateDisposition, EventAdmissionStatus, PropagationStatus
from .graph_update import build_invalidated_graph
from .logic import LogicalGroupEvaluator
from .mapper import DirectInvalidationMapper
from .transitions import transition_status


def _critical(dependency: PlanDependency) -> bool:
    return dependency.is_hard or dependency.criticality.upper() in {"CRITICAL", "HIGH"}


def _empty_direct(event_id: str) -> DirectInvalidationResult:
    return DirectInvalidationResult(
        event_id=event_id,
        matched_dependency_ids=(),
        matched_node_ids=(),
        matched_hyperedge_ids=(),
        new_status_by_object={},
        unmatched_reason="EVENT_NOT_ADMITTED",
        ambiguous_matches=(),
        hard_block_matches=(),
        critical_matches=(),
        warnings=(),
        errors=(),
    )


def _step_scope(
    plan: PlanVersion, action_ids: set[str]
) -> tuple[set[str], set[str], set[str]]:
    direct = {
        str(step["step_id"])
        for step in plan.plan_steps
        if str(step["action_id"]) in action_ids
    }
    children: dict[str, set[str]] = {}
    for step in plan.plan_steps:
        child = str(step["step_id"])
        for field in ("predecessor_step_ids", "dependency_step_ids"):
            for parent in step.get(field, []):
                children.setdefault(str(parent), set()).add(child)
    downstream: set[str] = set()
    queue = deque(sorted(direct))
    visited = set(direct)
    while queue:
        current = queue.popleft()
        for child in sorted(children.get(current, ())):
            if child in visited:
                continue
            visited.add(child)
            downstream.add(child)
            queue.append(child)
    all_steps = {str(step["step_id"]) for step in plan.plan_steps}
    return direct, downstream, all_steps - direct - downstream


class InvalidationPropagationEngine:
    def __init__(self, config: InvalidationConfig | None = None) -> None:
        self.config = config or InvalidationConfig()
        self.admission = EventAdmissionService(self.config)
        self.mapper = DirectInvalidationMapper()
        self.logical = LogicalGroupEvaluator()

    def propagate(
        self,
        *,
        event: AssuranceChangeEvent,
        graph: ACTAHGraph,
        plan_version: PlanVersion,
        dependencies: Sequence[PlanDependency],
        certificates: Sequence[AssuranceCertificate],
        certificate_dependencies: Sequence[CertificateDependency],
        completeness_report: DependencyCompletenessReport,
        at_time: Any,
        prior_events: Sequence[AssuranceChangeEvent] = (),
        duplicate_event_ids: Sequence[str] = (),
    ) -> InvalidationPropagationResult:
        started = perf_counter()
        now = utc_iso(at_time)
        before_fingerprint = graph.fingerprint()
        run_id = f"INVAL_{stable_hash({'event_id': event.event_id, 'plan_version_id': plan_version.plan_version_id, 'graph': before_fingerprint, 'engine': self.config.engine_version, 'config': self.config.config_hash()})[:24].upper()}"
        admission = self.admission.admit(
            event=event,
            graph=graph,
            plan_version=plan_version,
            dependencies=dependencies,
            at_time=now,
            prior_events=prior_events,
            duplicate_event_ids=duplicate_event_ids,
        )
        release_before = any(
            item.certificate_type == "PLAN"
            and item.release_eligibility == "ELIGIBLE"
            and item.revoked_at is None
            for item in certificates
        )
        completed_steps = {
            str(item["step_id"])
            for item in plan_version.plan_steps
            if str(item.get("status", "")).upper()
            in {"COMPLETED", "COMPLETE", "SUCCEEDED", "DONE"}
        }
        executing_steps = {
            str(item["step_id"])
            for item in plan_version.plan_steps
            if str(item.get("status", "")).upper()
            in {"EXECUTING", "IN_PROGRESS", "RUNNING"}
        }
        all_plan_steps = {str(item["step_id"]) for item in plan_version.plan_steps}
        future_steps = all_plan_steps - completed_steps - executing_steps
        if not admission.admitted:
            dispositions = {
                item.certificate_id: (
                    CertificateDisposition.ALREADY_REVOKED.value
                    if item.revoked_at
                    else CertificateDisposition.INCOMPLETE.value
                    if item.verification_status != "VERIFIED"
                    else CertificateDisposition.PRESERVE.value
                )
                for item in certificates
            }
            return self._finalize(
                run_id=run_id,
                event=event,
                admission=admission,
                direct=_empty_direct(event.event_id),
                graph=graph,
                graph_after=graph,
                dependencies=dependencies,
                object_changes=(),
                action_statuses={},
                direct_steps=set(),
                downstream_steps=set(),
                unaffected_steps={
                    str(item["step_id"]) for item in plan_version.plan_steps
                },
                completed_steps=completed_steps,
                executing_steps=executing_steps,
                future_steps=future_steps,
                logical_invalid=(),
                invalid_obligations=(),
                unknown_obligations=(),
                conflicted_obligations=(),
                dispositions=dispositions,
                release_before=release_before,
                release_after=release_before,
                hard_block=False,
                critical_lost=False,
                completeness=completeness_report,
                trace=(),
                visited_nodes=(),
                visited_edges=(),
                reason_codes=admission.reason_codes,
                warnings=admission.warnings,
                errors=(),
                status=PropagationStatus.REJECTED.value,
                started=started,
            )

        direct = self.mapper.match(event=event, graph=graph, dependencies=dependencies)
        dependency_map = {item.dependency_id: item for item in dependencies}
        direct_status = {
            key: value
            for key, value in direct.new_status_by_object.items()
            if key in dependency_map
        }
        node_statuses = {
            key: value
            for key, value in direct.new_status_by_object.items()
            if key in graph.node_map
        }
        edge_statuses: dict[str, str] = {}
        logical_results = {}
        suppressed_by_valid_or: set[str] = set()
        impacted_dependency_ids = {
            dependency_id
            for dependency_id in direct.matched_dependency_ids
            if direct_status.get(dependency_id) != "VALID"
        }
        for edge in sorted(graph.hyperedges, key=lambda item: item.hyperedge_id):
            member_dependencies = impacted_dependency_ids & set(edge.source_record_ids)
            if not member_dependencies:
                continue
            if edge.logical_operator is LogicalOperator.NONE:
                statuses = [direct_status[item] for item in sorted(member_dependencies)]
                proposed = (
                    "INVALID"
                    if "INVALID" in statuses
                    else "CONFLICTED"
                    if "CONFLICTED" in statuses
                    else "UNKNOWN"
                    if "UNKNOWN" in statuses
                    else "VALID"
                )
                edge_statuses[edge.hyperedge_id] = transition_status(
                    edge.status, proposed
                ).value
                continue
            evaluation = self.logical.evaluate(
                graph=graph,
                hyperedge=edge,
                at_time=now,
                status_overrides=node_statuses,
                value_overrides={
                    node_id: event.payload.get("new_value")
                    for node_id in edge.source_node_ids
                    if event.payload.get("new_value") is not None
                },
            )
            logical_results[edge.hyperedge_id] = evaluation
            edge_statuses[edge.hyperedge_id] = evaluation.status
            if (
                edge.logical_operator is LogicalOperator.OR
                and evaluation.status == "VALID"
            ):
                suppressed_by_valid_or.update(member_dependencies)

        effective = impacted_dependency_ids - suppressed_by_valid_or
        action_statuses: dict[str, str] = {}
        direct_target_nodes: set[str] = set()
        for edge in sorted(graph.hyperedges, key=lambda item: item.hyperedge_id):
            dependency_ids = effective & set(edge.source_record_ids)
            if not dependency_ids:
                continue
            proposed = edge_statuses.get(edge.hyperedge_id)
            if proposed is None:
                values = [direct_status[item] for item in sorted(dependency_ids)]
                proposed = (
                    "INVALID"
                    if "INVALID" in values
                    else "CONFLICTED"
                    if "CONFLICTED" in values
                    else "UNKNOWN"
                )
            for target_id in edge.target_node_ids:
                target = graph.node_map.get(target_id)
                if target is None:
                    continue
                direct_target_nodes.add(target_id)
                if (
                    target.node_type is ACTAHNodeType.ACTION
                    and target.canonical_source_id
                ):
                    action_statuses[target.canonical_source_id] = transition_status(
                        action_statuses.get(
                            target.canonical_source_id, target.status.value
                        ),
                        proposed,
                    ).value
                    node_statuses[target_id] = action_statuses[
                        target.canonical_source_id
                    ]

        hard_block_matches = {
            dependency_id
            for dependency_id in direct.hard_block_matches
            if direct_status.get(dependency_id) == "INVALID"
        }
        hard_block = bool(hard_block_matches)
        if hard_block:
            for dependency_id in sorted(hard_block_matches):
                dependency = dependency_map[dependency_id]
                if dependency.action_id != "PLAN_SCOPE":
                    action_statuses[dependency.action_id] = "INVALID"
                    for node in graph.nodes:
                        if (
                            node.node_type is ACTAHNodeType.ACTION
                            and node.canonical_source_id == dependency.action_id
                        ):
                            node_statuses[node.node_id] = "INVALID"

        direct_steps, downstream_steps, unaffected_steps = _step_scope(
            plan_version, set(action_statuses)
        )
        step_statuses: dict[str, str] = {}
        for step in plan_version.plan_steps:
            step_id = str(step["step_id"])
            action_id = str(step["action_id"])
            if step_id in direct_steps:
                step_statuses[step_id] = action_statuses[action_id]
            elif step_id in downstream_steps:
                step_statuses[step_id] = "UNKNOWN"
        for node in graph.nodes:
            if (
                node.node_type is ACTAHNodeType.PLAN_STEP
                and node.canonical_source_id in step_statuses
            ):
                node_statuses[node.node_id] = transition_status(
                    node.status, step_statuses[node.canonical_source_id]
                ).value

        obligation_ids = {
            dependency_map[item].dependency_source_id
            for item in effective
            if dependency_map[item].dependency_type
            in {"PRECONDITION", "CONFIRMATION", "RELEASE_OBLIGATION"}
            or dependency_map[item].relation_type in {"BLOCKS", "CONTRADICTS"}
        }
        invalid_obligations = tuple(
            sorted(
                dependency_map[item].dependency_source_id
                for item in effective
                if direct_status[item] == "INVALID"
                and dependency_map[item].dependency_source_id in obligation_ids
            )
        )
        unknown_obligations = tuple(
            sorted(
                dependency_map[item].dependency_source_id
                for item in effective
                if direct_status[item] == "UNKNOWN"
                and dependency_map[item].dependency_source_id in obligation_ids
            )
        )
        conflicted_obligations = tuple(
            sorted(
                dependency_map[item].dependency_source_id
                for item in effective
                if direct_status[item] == "CONFLICTED"
                and dependency_map[item].dependency_source_id in obligation_ids
            )
        )

        links_by_certificate: dict[str, list[CertificateDependency]] = {}
        for link in certificate_dependencies:
            links_by_certificate.setdefault(link.certificate_id, []).append(link)
        dispositions: dict[str, str] = {}
        completeness_ok = (
            completeness_report.dependency_completeness_assumption_satisfied
        )
        for certificate in sorted(certificates, key=lambda item: item.certificate_id):
            if certificate.revoked_at is not None:
                disposition = CertificateDisposition.ALREADY_REVOKED
            elif certificate.verification_status != "VERIFIED":
                disposition = CertificateDisposition.INCOMPLETE
            else:
                impacted_links = [
                    link
                    for link in links_by_certificate.get(certificate.certificate_id, [])
                    if link.dependency_id in effective
                ]
                invalid_critical = any(
                    direct_status.get(link.dependency_id) == "INVALID"
                    and link.is_critical
                    for link in impacted_links
                )
                uncertain = any(
                    direct_status.get(link.dependency_id) in {"UNKNOWN", "CONFLICTED"}
                    for link in impacted_links
                )
                action_status = action_statuses.get(certificate.action_id or "")
                if hard_block or invalid_critical or action_status == "INVALID":
                    disposition = CertificateDisposition.REVOKE
                elif (
                    uncertain
                    or action_status in {"UNKNOWN", "CONFLICTED"}
                    or not completeness_ok
                    or direct.ambiguous_matches
                ):
                    disposition = CertificateDisposition.RECHECK_REQUIRED
                elif certificate.certificate_type == "PLAN" and any(
                    value == "INVALID" for value in action_statuses.values()
                ):
                    disposition = CertificateDisposition.REVOKE
                elif certificate.certificate_type == "PLAN" and any(
                    value in {"UNKNOWN", "CONFLICTED"}
                    for value in action_statuses.values()
                ):
                    disposition = CertificateDisposition.RECHECK_REQUIRED
                else:
                    disposition = CertificateDisposition.PRESERVE
            dispositions[certificate.certificate_id] = disposition.value

        revoked_ids = {key for key, value in dispositions.items() if value == "REVOKE"}
        recheck_ids = {
            key for key, value in dispositions.items() if value == "RECHECK_REQUIRED"
        }
        plan_certificates = {
            item.certificate_id
            for item in certificates
            if item.certificate_type == "PLAN"
        }
        critical_lost = any(
            item in effective
            and _critical(dependency_map[item])
            and direct_status[item] != "VALID"
            for item in impacted_dependency_ids
        )
        release_after = bool(
            release_before
            and completeness_ok
            and not hard_block
            and not critical_lost
            and not (plan_certificates & (revoked_ids | recheck_ids))
        )

        certificate_node_statuses = {}
        for node in graph.nodes:
            if node.node_type is not ACTAHNodeType.ASSURANCE_CERTIFICATE:
                continue
            certificate_id = str(node.canonical_source_id)
            if certificate_id in revoked_ids:
                certificate_node_statuses[node.node_id] = "INVALID"
            elif certificate_id in recheck_ids:
                certificate_node_statuses[node.node_id] = "UNKNOWN"
        node_statuses.update(certificate_node_statuses)
        graph_after = build_invalidated_graph(
            graph=graph,
            event=event,
            node_statuses=node_statuses,
            edge_statuses=edge_statuses,
            revoked_certificate_ids=tuple(sorted(revoked_ids)),
            recheck_certificate_ids=tuple(sorted(recheck_ids)),
            direct_node_ids=direct.matched_node_ids,
            created_at=now,
            release_after=release_after,
        )

        changes: list[ObjectStatusChange] = []
        for dependency_id, status in sorted(direct_status.items()):
            dependency = dependency_map[dependency_id]
            if status != dependency.current_status:
                changes.append(
                    ObjectStatusChange(
                        object_id=dependency_id,
                        object_type="PLAN_DEPENDENCY",
                        previous_status=dependency.current_status,
                        new_status=status,
                        trigger_id=event.event_id,
                        parent_cause_ids=(event.event_id,),
                        logical_rule=event.event_type,
                        authority_level=event.authority_level,
                        occurred_at=now,
                        reason_code=f"DIRECT_{event.event_type}",
                    )
                )
        for object_id, status in sorted(node_statuses.items()):
            previous = graph.node_map[object_id].status.value
            if status != previous:
                changes.append(
                    ObjectStatusChange(
                        object_id=object_id,
                        object_type=graph.node_map[object_id].node_type.value,
                        previous_status=previous,
                        new_status=status,
                        trigger_id=event.event_id,
                        parent_cause_ids=tuple(sorted(direct.matched_dependency_ids)),
                        logical_rule="WORKLIST_IMPACT_CLOSURE",
                        authority_level=event.authority_level,
                        occurred_at=now,
                        reason_code="TRANSITIVE_ASSURANCE_IMPACT",
                    )
                )
        for edge_id, status in sorted(edge_statuses.items()):
            previous = graph.hyperedge_map[edge_id].status.value
            if status != previous:
                changes.append(
                    ObjectStatusChange(
                        object_id=edge_id,
                        object_type="ACTAH_HYPEREDGE",
                        previous_status=previous,
                        new_status=status,
                        trigger_id=event.event_id,
                        parent_cause_ids=tuple(sorted(direct.matched_dependency_ids)),
                        logical_rule=graph.hyperedge_map[
                            edge_id
                        ].logical_operator.value,
                        authority_level=event.authority_level,
                        occurred_at=now,
                        reason_code="LOGICAL_GROUP_REEVALUATED",
                    )
                )

        seed_nodes = sorted(set(direct.matched_node_ids) | direct_target_nodes)
        queue = deque(seed_nodes)
        visited_nodes: set[str] = set()
        visited_edges: set[str] = set()
        while queue:
            current = queue.popleft()
            if current in visited_nodes:
                continue
            visited_nodes.add(current)
            for edge in sorted(
                (*graph.incoming(current), *graph.outgoing(current)),
                key=lambda item: item.hyperedge_id,
            ):
                visited_edges.add(edge.hyperedge_id)
                for target in graph.dependents_of(current):
                    if target.node_id not in visited_nodes:
                        queue.append(target.node_id)
        trace = tuple(
            PropagationTraceEntry(
                sequence=index,
                object_id=item.object_id,
                object_type=item.object_type,
                previous_status=item.previous_status,
                new_status=item.new_status,
                trigger=item.trigger_id,
                parent_causes=item.parent_cause_ids,
                logical_rule=item.logical_rule,
                authority=item.authority_level,
                occurred_at=item.occurred_at,
                reason_code=item.reason_code,
            )
            for index, item in enumerate(
                sorted(changes, key=lambda item: (item.object_type, item.object_id)), 1
            )
        )
        propagation_reasons = set()
        if hard_block:
            propagation_reasons.add("HARD_BLOCK_DETECTED")
        if critical_lost:
            propagation_reasons.add("CRITICAL_ASSURANCE_LOST")
        if not completeness_ok:
            propagation_reasons.add("DEPENDENCY_COMPLETENESS_UNSATISFIED")
        return self._finalize(
            run_id=run_id,
            event=event,
            admission=admission,
            direct=direct,
            graph=graph,
            graph_after=graph_after,
            dependencies=dependencies,
            object_changes=tuple(changes),
            action_statuses=action_statuses,
            direct_steps=direct_steps,
            downstream_steps=downstream_steps,
            unaffected_steps=unaffected_steps,
            completed_steps=completed_steps,
            executing_steps=executing_steps,
            future_steps=future_steps,
            logical_invalid=tuple(
                sorted(
                    edge_id
                    for edge_id, item in logical_results.items()
                    if item.status == "INVALID"
                )
            ),
            invalid_obligations=invalid_obligations,
            unknown_obligations=unknown_obligations,
            conflicted_obligations=conflicted_obligations,
            dispositions=dispositions,
            release_before=release_before,
            release_after=release_after,
            hard_block=hard_block,
            critical_lost=critical_lost,
            completeness=completeness_report,
            trace=trace,
            visited_nodes=tuple(sorted(visited_nodes)),
            visited_edges=tuple(sorted(visited_edges)),
            reason_codes=tuple(sorted(propagation_reasons)),
            warnings=tuple(sorted(set((*direct.warnings, *admission.warnings)))),
            errors=direct.errors,
            status=(
                PropagationStatus.INCOMPLETE.value
                if not completeness_ok or direct.ambiguous_matches
                else PropagationStatus.COMPLETED.value
            ),
            started=started,
        )

    def _finalize(
        self,
        *,
        run_id: str,
        event: AssuranceChangeEvent,
        admission: EventAdmissionResult,
        direct: DirectInvalidationResult,
        graph: ACTAHGraph,
        graph_after: ACTAHGraph,
        dependencies: Sequence[PlanDependency],
        object_changes: tuple[ObjectStatusChange, ...],
        action_statuses: dict[str, str],
        direct_steps: set[str],
        downstream_steps: set[str],
        unaffected_steps: set[str],
        completed_steps: set[str],
        executing_steps: set[str],
        future_steps: set[str],
        logical_invalid: tuple[str, ...],
        invalid_obligations: tuple[str, ...],
        unknown_obligations: tuple[str, ...],
        conflicted_obligations: tuple[str, ...],
        dispositions: dict[str, str],
        release_before: bool,
        release_after: bool,
        hard_block: bool,
        critical_lost: bool,
        completeness: DependencyCompletenessReport,
        trace: tuple[PropagationTraceEntry, ...],
        visited_nodes: tuple[str, ...],
        visited_edges: tuple[str, ...],
        reason_codes: tuple[str, ...],
        warnings: tuple[str, ...],
        errors: tuple[str, ...],
        status: str,
        started: float,
    ) -> InvalidationPropagationResult:
        dep_status = {
            item.object_id: item.new_status
            for item in object_changes
            if item.object_type == "PLAN_DEPENDENCY"
        }
        result = InvalidationPropagationResult(
            propagation_run_id=run_id,
            event=event,
            admission_result=admission,
            direct_invalidation_result=direct,
            object_status_changes=object_changes,
            invalidated_dependency_ids=tuple(
                sorted(key for key, value in dep_status.items() if value == "INVALID")
            ),
            unknown_dependency_ids=tuple(
                sorted(key for key, value in dep_status.items() if value == "UNKNOWN")
            ),
            conflicted_dependency_ids=tuple(
                sorted(
                    key for key, value in dep_status.items() if value == "CONFLICTED"
                )
            ),
            invalidated_logical_group_ids=logical_invalid,
            invalidated_obligation_ids=invalid_obligations,
            unknown_obligation_ids=unknown_obligations,
            conflicted_obligation_ids=conflicted_obligations,
            affected_action_ids=tuple(sorted(action_statuses)),
            invalidated_action_ids=tuple(
                sorted(
                    key for key, value in action_statuses.items() if value == "INVALID"
                )
            ),
            unknown_action_ids=tuple(
                sorted(
                    key for key, value in action_statuses.items() if value == "UNKNOWN"
                )
            ),
            conflicted_action_ids=tuple(
                sorted(
                    key
                    for key, value in action_statuses.items()
                    if value == "CONFLICTED"
                )
            ),
            affected_plan_step_ids=tuple(sorted(direct_steps)),
            affected_downstream_step_ids=tuple(sorted(downstream_steps)),
            unaffected_plan_step_ids=tuple(sorted(unaffected_steps)),
            completed_plan_step_ids=tuple(sorted(completed_steps)),
            currently_executing_plan_step_ids=tuple(sorted(executing_steps)),
            future_plan_step_ids=tuple(sorted(future_steps)),
            revoked_certificate_ids=tuple(
                sorted(key for key, value in dispositions.items() if value == "REVOKE")
            ),
            preservable_certificate_ids=tuple(
                sorted(
                    key for key, value in dispositions.items() if value == "PRESERVE"
                )
            ),
            recheck_required_certificate_ids=tuple(
                sorted(
                    key
                    for key, value in dispositions.items()
                    if value == "RECHECK_REQUIRED"
                )
            ),
            already_revoked_certificate_ids=tuple(
                sorted(
                    key
                    for key, value in dispositions.items()
                    if value == "ALREADY_REVOKED"
                )
            ),
            incomplete_certificate_ids=tuple(
                sorted(
                    key for key, value in dispositions.items() if value == "INCOMPLETE"
                )
            ),
            certificate_dispositions=dict(sorted(dispositions.items())),
            plan_release_eligibility_before=release_before,
            plan_release_eligibility_after=release_after,
            release_eligibility_changed=release_before != release_after,
            hard_block_detected=hard_block,
            critical_assurance_lost=critical_lost,
            dependency_completeness_assumption_satisfied=completeness.dependency_completeness_assumption_satisfied,
            theorem_preconditions_satisfied=(
                completeness.dependency_completeness_assumption_satisfied
                and admission.status == EventAdmissionStatus.ADMITTED.value
                and not direct.ambiguous_matches
            ),
            unresolved_unknowns=tuple(
                sorted(
                    set(key for key, value in dep_status.items() if value == "UNKNOWN")
                    | set(unknown_obligations)
                    | {
                        key
                        for key, value in action_statuses.items()
                        if value == "UNKNOWN"
                    }
                )
            ),
            unresolved_conflicts=tuple(
                sorted(
                    set(
                        key
                        for key, value in dep_status.items()
                        if value == "CONFLICTED"
                    )
                    | set(conflicted_obligations)
                    | {
                        key
                        for key, value in action_statuses.items()
                        if value == "CONFLICTED"
                    }
                )
            ),
            propagation_trace=trace,
            reason_codes=tuple(sorted(set(reason_codes))),
            warnings=tuple(sorted(set(warnings))),
            errors=tuple(sorted(set(errors))),
            graph_fingerprint_before=graph.fingerprint(),
            graph_fingerprint_after=graph_after.fingerprint(),
            visited_node_ids=visited_nodes,
            visited_edge_ids=visited_edges,
            latency_ms=round((perf_counter() - started) * 1000, 6),
            propagation_hash="PENDING",
            status=status,
            graph_after=graph_after,
        )
        return replace(result, propagation_hash=stable_hash(result.semantic_dict()))


__all__ = ["InvalidationPropagationEngine"]
