"""Exact event-to-PlanDependency direct invalidation mapping."""

from __future__ import annotations

from collections.abc import Sequence

from ..contracts import PlanDependency
from ..graph import ACTAHGraph
from .contracts import AssuranceChangeEvent, DirectInvalidationResult
from .enums import AssuranceChangeEventType
from .transitions import transition_status


def _event_status(event: AssuranceChangeEvent) -> str:
    if event.event_type == AssuranceChangeEventType.STATE_CHANGED.value:
        return event.new_status or "UNKNOWN"
    if event.event_type == AssuranceChangeEventType.STATE_EXPIRED.value:
        return "UNKNOWN"
    if event.event_type == AssuranceChangeEventType.SENSOR_CONFLICT.value:
        return "CONFLICTED"
    if event.event_type == AssuranceChangeEventType.EVIDENCE_CONTRADICTED.value:
        return event.new_status or "CONFLICTED"
    if event.event_type in {
        AssuranceChangeEventType.RULE_SUPERSEDED.value,
        AssuranceChangeEventType.CONFIRMATION_EXPIRED.value,
        AssuranceChangeEventType.HARD_BLOCK_ACTIVATED.value,
    }:
        return "INVALID"
    if event.event_type == AssuranceChangeEventType.RESOURCE_VERSION_CHANGED.value:
        return "UNKNOWN"
    return "UNKNOWN"


class DirectInvalidationMapper:
    def match(
        self,
        *,
        event: AssuranceChangeEvent,
        graph: ACTAHGraph,
        dependencies: Sequence[PlanDependency],
    ) -> DirectInvalidationResult:
        warnings: set[str] = set()
        matched: list[PlanDependency] = []
        for dependency in dependencies:
            if dependency.dependency_source_id != event.subject_id and (
                f"{dependency.dependency_type}:{dependency.dependency_source_id}"
                != event.subject_id
            ):
                continue
            if (
                event.subject_version_before
                and dependency.source_version
                and dependency.source_version != event.subject_version_before
            ):
                continue
            if (
                event.snapshot_id_before
                and dependency.snapshot_id
                and dependency.snapshot_id != event.snapshot_id_before
            ):
                continue
            event_field = event.payload.get("field")
            dependency_field = dependency.metadata.get("state_field")
            if event_field and dependency_field and event_field != dependency_field:
                continue
            if (
                event_field
                and not dependency_field
                and dependency.dependency_type == "STATE"
            ):
                warnings.add("STATE_FIELD_BINDING_UNAVAILABLE_SUBJECT_LEVEL_MATCH")
            matched.append(dependency)
        matched.sort(key=lambda item: item.dependency_id)
        status_by_object: dict[str, str] = {}
        node_ids: set[str] = set()
        edge_ids: set[str] = set()
        proposed = _event_status(event)
        for dependency in matched:
            transitioned = transition_status(
                dependency.current_status, proposed, allow_recovery=False
            ).value
            status_by_object[dependency.dependency_id] = transitioned
            for node in graph.nodes:
                if node.payload.get("dependency_id") == dependency.dependency_id:
                    node_ids.add(node.node_id)
                    status_by_object[node.node_id] = transitioned
            for edge in graph.hyperedges:
                if dependency.dependency_id in edge.source_record_ids:
                    edge_ids.add(edge.hyperedge_id)
        ambiguous: set[str] = set()
        by_scope: dict[tuple[str, str], set[str | None]] = {}
        for item in matched:
            by_scope.setdefault((item.plan_step_id, item.action_id), set()).add(
                item.source_version
            )
        for scope, versions in by_scope.items():
            if len(versions) > 1:
                ambiguous.add(f"{scope[0]}:{scope[1]}")
        hard_blocks = tuple(
            item.dependency_id
            for item in matched
            if event.event_type == AssuranceChangeEventType.HARD_BLOCK_ACTIVATED.value
            or (item.is_hard and item.relation_type in {"BLOCKS", "CONTRADICTS"})
        )
        critical = tuple(
            item.dependency_id
            for item in matched
            if item.is_hard or item.criticality.upper() in {"CRITICAL", "HIGH"}
        )
        return DirectInvalidationResult(
            event_id=event.event_id,
            matched_dependency_ids=tuple(item.dependency_id for item in matched),
            matched_node_ids=tuple(sorted(node_ids)),
            matched_hyperedge_ids=tuple(sorted(edge_ids)),
            new_status_by_object=dict(sorted(status_by_object.items())),
            unmatched_reason=None if matched else "NO_EXACT_DEPENDENCY_MATCH",
            ambiguous_matches=tuple(sorted(ambiguous)),
            hard_block_matches=tuple(sorted(hard_blocks)),
            critical_matches=tuple(sorted(critical)),
            warnings=tuple(sorted(warnings)),
            errors=(),
        )


__all__ = ["DirectInvalidationMapper"]
