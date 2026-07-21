"""Deterministic schema/authority/scope/time/version event admission."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from ..contracts import PlanDependency, PlanVersion
from ..contracts.common import parse_utc_iso, utc_iso
from ..graph import ACTAHGraph
from .config import InvalidationConfig
from .contracts import AssuranceChangeEvent, EventAdmissionResult
from .enums import AssuranceChangeEventType, EventAdmissionStatus


_SUBJECT_COMPATIBILITY = {
    "STATE_CHANGED": {"DYNAMIC_STATE"},
    "STATE_EXPIRED": {"DYNAMIC_STATE"},
    "SENSOR_CONFLICT": {"DYNAMIC_STATE"},
    "EVIDENCE_CONTRADICTED": {"EVIDENCE"},
    "RULE_SUPERSEDED": {"RULE"},
    "CONFIRMATION_EXPIRED": {"HUMAN_CONFIRMATION"},
    "RESOURCE_VERSION_CHANGED": {"RESOURCE_VERSION"},
    "HARD_BLOCK_ACTIVATED": {
        "DYNAMIC_STATE",
        "RULE",
        "EVIDENCE",
        "PRECONDITION",
        "SAFETY_OBLIGATION",
        "RELEASE_OBLIGATION",
    },
}

_AUTHORITY_TOKENS = {
    "STATE_CHANGED": ("state", "sensor", "system_derived"),
    "STATE_EXPIRED": ("state", "sensor", "system_derived"),
    "SENSOR_CONFLICT": ("state", "sensor"),
    "EVIDENCE_CONTRADICTED": ("evidence", "reviewed", "official"),
    "RULE_SUPERSEDED": ("rule", "policy", "registry", "statutory"),
    "CONFIRMATION_EXPIRED": ("hitl", "human_confirmation", "system_derived"),
    "RESOURCE_VERSION_CHANGED": ("system", "resource", "policy", "registry"),
    "HARD_BLOCK_ACTIVATED": ("safety", "rule", "state", "final_gate"),
}


class EventAdmissionService:
    def __init__(self, config: InvalidationConfig | None = None) -> None:
        self.config = config or InvalidationConfig()

    def admit(
        self,
        *,
        event: AssuranceChangeEvent,
        graph: ACTAHGraph,
        plan_version: PlanVersion,
        dependencies: Sequence[PlanDependency],
        at_time: datetime | str,
        prior_events: Sequence[AssuranceChangeEvent] = (),
        duplicate_event_ids: Sequence[str] = (),
    ) -> EventAdmissionResult:
        now = parse_utc_iso(at_time) if isinstance(at_time, str) else at_time
        reasons: set[str] = set()
        warnings: set[str] = set()
        if event.event_id in set(duplicate_event_ids):
            return EventAdmissionResult(
                event_id=event.event_id,
                status=EventAdmissionStatus.DUPLICATE.value,
                reason_codes=("DUPLICATE_EVENT",),
                warnings=(),
                matched_subject_node_ids=(),
                checked_at=utc_iso(now),
            )
        if event.scene_id != graph.scene_id or event.incident_id != graph.incident_id:
            reasons.add("SCOPE_SCENE_INCIDENT_MISMATCH")
        if event.plan_id is not None and event.plan_id != plan_version.plan_id:
            reasons.add("SCOPE_PLAN_MISMATCH")
        if (
            event.plan_version_id is not None
            and event.plan_version_id != plan_version.plan_version_id
        ):
            reasons.add("SCOPE_PLAN_VERSION_MISMATCH")
        if event.subject_type not in _SUBJECT_COMPATIBILITY[event.event_type]:
            reasons.add("EVENT_SUBJECT_TYPE_INCOMPATIBLE")
        authority = event.authority_level.lower()
        if "agent_brain" in authority or authority in {"llm", "model"}:
            reasons.add("AGENT_BRAIN_EVENT_AUTHORITY_FORBIDDEN")
        elif not any(
            token in authority for token in _AUTHORITY_TOKENS[event.event_type]
        ):
            reasons.add("EVENT_AUTHORITY_REJECTED")
        effective = parse_utc_iso(event.effective_at)
        if effective > now:
            reasons.add("FUTURE_EVENT")
        if self.config.reject_events_older_than_graph and effective < parse_utc_iso(
            graph.created_at
        ):
            reasons.add("STALE_EVENT")
        same_subject_prior = [
            item
            for item in prior_events
            if item.subject_type == event.subject_type
            and item.subject_id == event.subject_id
            and item.scene_id == event.scene_id
            and item.incident_id == event.incident_id
        ]
        if same_subject_prior and effective <= max(
            parse_utc_iso(item.effective_at) for item in same_subject_prior
        ):
            reasons.add("OUT_OF_ORDER_EVENT")
        if not event.subject_version_before:
            reasons.add("SOURCE_VERSION_MISSING")
        if (
            event.event_type
            in {
                AssuranceChangeEventType.RULE_SUPERSEDED.value,
                AssuranceChangeEventType.RESOURCE_VERSION_CHANGED.value,
                AssuranceChangeEventType.STATE_CHANGED.value,
            }
            and not event.subject_version_after
        ):
            reasons.add("NEW_SOURCE_VERSION_MISSING")

        subject_nodes = tuple(
            sorted(
                item.node_id
                for item in graph.nodes
                if item.node_type.value == event.subject_type
                and (
                    item.canonical_source_id == event.subject_id
                    or str(item.canonical_source_id).endswith(f":{event.subject_id}")
                )
            )
        )
        dependency_matches = [
            item
            for item in dependencies
            if item.dependency_source_id == event.subject_id
            or f"{item.dependency_type}:{item.dependency_source_id}" == event.subject_id
        ]
        if not subject_nodes and not dependency_matches:
            reasons.add("UNKNOWN_EVENT_SUBJECT")
        current_versions = {
            item.source_version for item in dependency_matches if item.source_version
        }
        if current_versions and event.subject_version_before not in current_versions:
            reasons.add("SOURCE_VERSION_MISMATCH")
        snapshots = {
            item.snapshot_id for item in dependency_matches if item.snapshot_id
        }
        if (
            event.snapshot_id_before
            and snapshots
            and event.snapshot_id_before not in snapshots
        ):
            reasons.add("SNAPSHOT_LINEAGE_MISMATCH")
        if (
            event.subject_type == "DYNAMIC_STATE"
            and len(snapshots) > 1
            and not event.snapshot_id_before
        ):
            reasons.add("AMBIGUOUS_SNAPSHOT_SCOPE")
        status = (
            EventAdmissionStatus.REJECTED.value
            if reasons
            else EventAdmissionStatus.ADMITTED.value
        )
        return EventAdmissionResult(
            event_id=event.event_id,
            status=status,
            reason_codes=tuple(sorted(reasons)),
            warnings=tuple(sorted(warnings)),
            matched_subject_node_ids=subject_nodes,
            checked_at=utc_iso(now),
        )


__all__ = ["EventAdmissionService"]
