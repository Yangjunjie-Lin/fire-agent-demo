"""Repository layer for versioned assurance records.

SQL is intentionally confined to this module.  Repositories do not swallow
database errors and return typed contracts rather than sqlite rows.
"""

from __future__ import annotations

import sqlite3
from typing import TYPE_CHECKING, Any, Generic, TypeVar

from ..contracts import (
    AssuranceCertificate,
    AssuranceEvent,
    CertificateDependency,
    PlanDependency,
    PlanVersion,
    StateDelta,
    StateEvent,
    StateSnapshot,
    VerificationCacheEntry,
    utc_iso,
)
from ..graph.errors import ACTAHPersistenceError
from ..graph.graph import ACTAHGraph
from ..contracts.common import stable_hash
from .database import _json, _load

if TYPE_CHECKING:
    from ..dependency.contracts import (
        DependencyCandidate,
        DependencyCompilationRecord,
    )
    from ..invalidation.contracts import (
        CertificateRevocationRecord,
        InvalidationObjectChangeRecord,
        InvalidationRunRecord,
    )
    from ..mode_selection.contracts import (
        AssuranceModeDecision,
        ModeSelectionRunRecord,
    )
    from ..repair.contracts import MARPProblem, MARPSolution


T = TypeVar("T")


class _Repository(Generic[T]):
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def _one(self, query: str, params: tuple[Any, ...]) -> sqlite3.Row | None:
        return self.connection.execute(query, params).fetchone()

    def _all(self, query: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        return list(self.connection.execute(query, params).fetchall())


def _common(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "schema_version": row["schema_version"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "source": row["source"],
        "provenance": _load(row["provenance_json"], {}),
        "metadata": _load(row["metadata_json"], {}),
    }


def _snapshot(row: sqlite3.Row) -> StateSnapshot:
    return StateSnapshot(
        snapshot_id=row["snapshot_id"],
        scene_id=row["scene_id"],
        incident_id=row["incident_id"],
        snapshot_version=row["snapshot_version"],
        captured_at=row["captured_at"],
        source_event_ids=_load(row["source_event_ids_json"], []),
        entity_states=_load(row["entity_states_json"], {}),
        source_versions=_load(row["source_versions_json"], {}),
        completeness_status=row["completeness_status"],
        confidence_summary=_load(row["confidence_summary_json"], {}),
        conflict_summary=_load(row["conflict_summary_json"], {}),
        freshness_summary=_load(row["freshness_summary_json"], {}),
        snapshot_hash=row["snapshot_hash"],
        **_common(row),
    )


class StateSnapshotRepository(_Repository[StateSnapshot]):
    def create(self, record: StateSnapshot) -> StateSnapshot:
        self.connection.execute(
            """INSERT INTO state_snapshots (snapshot_id,scene_id,incident_id,snapshot_version,captured_at,source_event_ids_json,entity_states_json,source_versions_json,completeness_status,confidence_summary_json,conflict_summary_json,freshness_summary_json,snapshot_hash,schema_version,created_at,updated_at,source,provenance_json,metadata_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.snapshot_id,
                record.scene_id,
                record.incident_id,
                record.snapshot_version,
                record.captured_at,
                _json(record.source_event_ids),
                _json(record.entity_states),
                _json(record.source_versions),
                record.completeness_status,
                _json(record.confidence_summary),
                _json(record.conflict_summary),
                _json(record.freshness_summary),
                record.snapshot_hash,
                record.schema_version,
                record.created_at,
                record.updated_at,
                record.source,
                _json(record.provenance),
                _json(record.metadata),
            ),
        )
        return record

    def get(self, snapshot_id: str) -> StateSnapshot | None:
        row = self._one(
            "SELECT * FROM state_snapshots WHERE snapshot_id = ?", (snapshot_id,)
        )
        return None if row is None else _snapshot(row)

    def list_by_scene(
        self, scene_id: str, incident_id: str | None = None
    ) -> list[StateSnapshot]:
        if incident_id is None:
            rows = self._all(
                "SELECT * FROM state_snapshots WHERE scene_id = ? ORDER BY snapshot_version",
                (scene_id,),
            )
        else:
            rows = self._all(
                "SELECT * FROM state_snapshots WHERE scene_id = ? AND incident_id = ? ORDER BY snapshot_version",
                (scene_id, incident_id),
            )
        return [_snapshot(row) for row in rows]


def _delta(row: sqlite3.Row) -> StateDelta:
    return StateDelta(
        delta_id=row["delta_id"],
        scene_id=row["scene_id"],
        incident_id=row["incident_id"],
        from_snapshot_id=row["from_snapshot_id"],
        to_snapshot_id=row["to_snapshot_id"],
        changed_entities=_load(row["changed_entities_json"], []),
        added_entities=_load(row["added_entities_json"], []),
        removed_entities=_load(row["removed_entities_json"], []),
        changed_fields=_load(row["changed_fields_json"], {}),
        trigger_event_ids=_load(row["trigger_event_ids_json"], []),
        detected_at=row["detected_at"],
        delta_hash=row["delta_hash"],
        **_common(row),
    )


class StateDeltaRepository(_Repository[StateDelta]):
    def create(self, record: StateDelta) -> StateDelta:
        self.connection.execute(
            """INSERT INTO state_deltas (delta_id,scene_id,incident_id,from_snapshot_id,to_snapshot_id,changed_entities_json,added_entities_json,removed_entities_json,changed_fields_json,trigger_event_ids_json,detected_at,delta_hash,schema_version,created_at,updated_at,source,provenance_json,metadata_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.delta_id,
                record.scene_id,
                record.incident_id,
                record.from_snapshot_id,
                record.to_snapshot_id,
                _json(record.changed_entities),
                _json(record.added_entities),
                _json(record.removed_entities),
                _json(record.changed_fields),
                _json(record.trigger_event_ids),
                record.detected_at,
                record.delta_hash,
                record.schema_version,
                record.created_at,
                record.updated_at,
                record.source,
                _json(record.provenance),
                _json(record.metadata),
            ),
        )
        return record

    def get(self, delta_id: str) -> StateDelta | None:
        row = self._one("SELECT * FROM state_deltas WHERE delta_id = ?", (delta_id,))
        return None if row is None else _delta(row)

    def list_between(
        self, from_snapshot_id: str, to_snapshot_id: str
    ) -> list[StateDelta]:
        return [
            _delta(row)
            for row in self._all(
                "SELECT * FROM state_deltas WHERE from_snapshot_id = ? AND to_snapshot_id = ?",
                (from_snapshot_id, to_snapshot_id),
            )
        ]


class StateEventRepository(_Repository[StateEvent]):
    def create(self, record: StateEvent) -> StateEvent:
        self.connection.execute(
            """INSERT INTO state_events (event_key,scene_id,incident_id,entity_id,event_type,previous_status,new_status,payload_json,source,created_at,observed_at,received_at,confidence,source_version,related_snapshot_id,schema_version,updated_at,provenance_json,metadata_json,previous_state_json,new_state_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.event_id,
                record.scene_id,
                record.incident_id,
                record.entity_id,
                record.event_type,
                (record.previous_state or {}).get("status"),
                (record.new_state or {}).get("status"),
                _json(record.payload),
                record.source,
                record.created_at,
                record.observed_at,
                record.received_at,
                record.confidence,
                record.source_version,
                record.related_snapshot_id,
                record.schema_version,
                record.updated_at,
                _json(record.provenance),
                _json(record.metadata),
                None if record.previous_state is None else _json(record.previous_state),
                None if record.new_state is None else _json(record.new_state),
            ),
        )
        return record

    def _from_row(self, row: sqlite3.Row) -> StateEvent:
        previous = _load(row["previous_state_json"], None)
        new = _load(row["new_state_json"], None)
        if previous is None and row["previous_status"] is not None:
            previous = {"status": row["previous_status"]}
        if new is None and row["new_status"] is not None:
            new = {"status": row["new_status"]}
        return StateEvent(
            event_id=row["event_key"] or f"LEGACY_STATE_EVENT_{row['event_id']}",
            scene_id=row["scene_id"] or "LEGACY",
            incident_id=row["incident_id"] or "LEGACY",
            entity_id=row["entity_id"],
            event_type=row["event_type"],
            previous_state=previous,
            new_state=new,
            payload=_load(row["payload_json"], {}),
            observed_at=row["observed_at"] or row["created_at"],
            received_at=row["received_at"] or row["created_at"],
            source=row["source"] or "legacy_state_events",
            confidence=float(
                row["confidence"] if row["confidence"] is not None else 0.0
            ),
            source_version=row["source_version"] or "legacy",
            related_snapshot_id=row["related_snapshot_id"],
            schema_version=row["schema_version"] or "a-cham-state-event-v1",
            created_at=row["created_at"],
            updated_at=row["updated_at"] or row["created_at"],
            provenance=_load(row["provenance_json"], {}),
            metadata=_load(row["metadata_json"], {}),
        )

    def get(self, event_id: str) -> StateEvent | None:
        row = self._one("SELECT * FROM state_events WHERE event_key = ?", (event_id,))
        return None if row is None else self._from_row(row)

    def list_by_scene(
        self, scene_id: str, incident_id: str | None = None
    ) -> list[StateEvent]:
        query = "SELECT * FROM state_events WHERE scene_id = ?"
        params: tuple[Any, ...] = (scene_id,)
        if incident_id is not None:
            query += " AND incident_id = ?"
            params += (incident_id,)
        query += " ORDER BY event_id"
        return [self._from_row(row) for row in self._all(query, params)]


def _plan(row: sqlite3.Row) -> PlanVersion:
    return PlanVersion(
        plan_id=row["plan_id"],
        plan_version_id=row["plan_version_id"],
        version_number=row["version_number"],
        parent_plan_version_id=row["parent_plan_version_id"],
        scene_id=row["scene_id"],
        incident_id=row["incident_id"],
        based_on_snapshot_id=row["based_on_snapshot_id"],
        trigger_event_ids=_load(row["trigger_event_ids_json"], []),
        planning_mode=row["planning_mode"],
        plan_steps=_load(row["plan_steps_json"], []),
        completed_step_ids=_load(row["completed_step_ids_json"], []),
        candidate_source=row["candidate_source"],
        agent_brain_trace_id=row["agent_brain_trace_id"],
        escp_result_id=row["escp_result_id"],
        verification_status=row["verification_status"],
        release_status=row["release_status"],
        plan_hash=row["plan_hash"],
        real_world_execution_allowed=bool(row["real_world_execution_allowed"]),
        **_common(row),
    )


class PlanVersionRepository(_Repository[PlanVersion]):
    def create(self, record: PlanVersion) -> PlanVersion:
        self.connection.execute(
            """INSERT INTO plan_versions (plan_version_id,plan_id,version_number,parent_plan_version_id,scene_id,incident_id,based_on_snapshot_id,trigger_event_ids_json,planning_mode,plan_steps_json,completed_step_ids_json,candidate_source,agent_brain_trace_id,escp_result_id,verification_status,release_status,plan_hash,real_world_execution_allowed,schema_version,created_at,updated_at,source,provenance_json,metadata_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.plan_version_id,
                record.plan_id,
                record.version_number,
                record.parent_plan_version_id,
                record.scene_id,
                record.incident_id,
                record.based_on_snapshot_id,
                _json(record.trigger_event_ids),
                record.planning_mode,
                _json(record.plan_steps),
                _json(record.completed_step_ids),
                record.candidate_source,
                record.agent_brain_trace_id,
                record.escp_result_id,
                record.verification_status,
                record.release_status,
                record.plan_hash,
                int(record.real_world_execution_allowed),
                record.schema_version,
                record.created_at,
                record.updated_at,
                record.source,
                _json(record.provenance),
                _json(record.metadata),
            ),
        )
        return record

    def get(self, plan_version_id: str) -> PlanVersion | None:
        row = self._one(
            "SELECT * FROM plan_versions WHERE plan_version_id = ?", (plan_version_id,)
        )
        return None if row is None else _plan(row)

    def list_by_plan(self, plan_id: str) -> list[PlanVersion]:
        return [
            _plan(row)
            for row in self._all(
                "SELECT * FROM plan_versions WHERE plan_id = ? ORDER BY version_number",
                (plan_id,),
            )
        ]


def _dependency(row: sqlite3.Row) -> PlanDependency:
    return PlanDependency(
        dependency_id=row["dependency_id"],
        plan_id=row["plan_id"],
        plan_version_id=row["plan_version_id"],
        plan_step_id=row["plan_step_id"],
        action_id=row["action_id"],
        dependency_type=row["dependency_type"],
        dependency_source_id=row["dependency_source_id"],
        relation_type=row["relation_type"],
        logical_group_id=row["logical_group_id"],
        logical_operator=row["logical_operator"],
        is_hard=bool(row["is_hard"]),
        criticality=row["criticality"],
        confidence=float(row["confidence"]),
        authority_level=row["authority_level"],
        valid_from=row["valid_from"],
        valid_until=row["valid_until"],
        source_version=row["source_version"],
        snapshot_id=row["snapshot_id"],
        invalidating_event_types=_load(row["invalidating_event_types_json"], []),
        propagation_policy=row["propagation_policy"],
        extraction_method=row["extraction_method"],
        validation_status=row["validation_status"],
        review_status=row["review_status"],
        current_status=row["current_status"],
        invalidation_reason=row["invalidation_reason"],
        **_common(row),
    )


class PlanDependencyRepository(_Repository[PlanDependency]):
    def create(self, record: PlanDependency) -> PlanDependency:
        self.connection.execute(
            """INSERT INTO plan_dependencies (dependency_id,plan_id,plan_version_id,plan_step_id,action_id,dependency_type,dependency_source_id,relation_type,logical_group_id,logical_operator,is_hard,criticality,confidence,authority_level,valid_from,valid_until,source_version,snapshot_id,invalidating_event_types_json,propagation_policy,extraction_method,validation_status,review_status,current_status,invalidation_reason,schema_version,created_at,updated_at,source,provenance_json,metadata_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.dependency_id,
                record.plan_id,
                record.plan_version_id,
                record.plan_step_id,
                record.action_id,
                record.dependency_type,
                record.dependency_source_id,
                record.relation_type,
                record.logical_group_id,
                record.logical_operator,
                int(record.is_hard),
                record.criticality,
                record.confidence,
                record.authority_level,
                record.valid_from,
                record.valid_until,
                record.source_version,
                record.snapshot_id,
                _json(record.invalidating_event_types),
                record.propagation_policy,
                record.extraction_method,
                record.validation_status,
                record.review_status,
                record.current_status,
                record.invalidation_reason,
                record.schema_version,
                record.created_at,
                record.updated_at,
                record.source,
                _json(record.provenance),
                _json(record.metadata),
            ),
        )
        return record

    def get(self, dependency_id: str) -> PlanDependency | None:
        row = self._one(
            "SELECT * FROM plan_dependencies WHERE dependency_id = ?", (dependency_id,)
        )
        return None if row is None else _dependency(row)

    def list_by_plan_version(self, plan_version_id: str) -> list[PlanDependency]:
        return [
            _dependency(row)
            for row in self._all(
                "SELECT * FROM plan_dependencies WHERE plan_version_id = ? ORDER BY dependency_id",
                (plan_version_id,),
            )
        ]


def _certificate(row: sqlite3.Row) -> AssuranceCertificate:
    return AssuranceCertificate(
        certificate_id=row["certificate_id"],
        certificate_type=row["certificate_type"],
        plan_id=row["plan_id"],
        plan_version_id=row["plan_version_id"],
        action_id=row["action_id"],
        plan_step_id=row["plan_step_id"],
        verification_status=row["verification_status"],
        release_eligibility=row["release_eligibility"],
        issued_by=row["issued_by"],
        verifier_name=row["verifier_name"],
        verifier_version=row["verifier_version"],
        policy_bundle_version=row["policy_bundle_version"],
        resource_bundle_hash=row["resource_bundle_hash"],
        snapshot_id=row["snapshot_id"],
        dependency_hash=row["dependency_hash"],
        proof_payload=_load(row["proof_payload_json"], {}),
        failure_reasons=_load(row["failure_reasons_json"], []),
        valid_from=row["valid_from"],
        valid_until=row["valid_until"],
        revoked_at=row["revoked_at"],
        revocation_reason=row["revocation_reason"],
        certificate_hash=row["certificate_hash"],
        real_world_execution_allowed=bool(row["real_world_execution_allowed"]),
        **_common(row),
    )


class AssuranceCertificateRepository(_Repository[AssuranceCertificate]):
    def create(self, record: AssuranceCertificate) -> AssuranceCertificate:
        self.connection.execute(
            """INSERT INTO assurance_certificates (certificate_id,certificate_type,plan_id,plan_version_id,action_id,plan_step_id,verification_status,release_eligibility,issued_by,verifier_name,verifier_version,policy_bundle_version,resource_bundle_hash,snapshot_id,dependency_hash,proof_payload_json,failure_reasons_json,valid_from,valid_until,revoked_at,revocation_reason,certificate_hash,real_world_execution_allowed,schema_version,created_at,updated_at,source,provenance_json,metadata_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.certificate_id,
                record.certificate_type,
                record.plan_id,
                record.plan_version_id,
                record.action_id,
                record.plan_step_id,
                record.verification_status,
                record.release_eligibility,
                record.issued_by,
                record.verifier_name,
                record.verifier_version,
                record.policy_bundle_version,
                record.resource_bundle_hash,
                record.snapshot_id,
                record.dependency_hash,
                _json(record.proof_payload),
                _json(record.failure_reasons),
                record.valid_from,
                record.valid_until,
                record.revoked_at,
                record.revocation_reason,
                record.certificate_hash,
                int(record.real_world_execution_allowed),
                record.schema_version,
                record.created_at,
                record.updated_at,
                record.source,
                _json(record.provenance),
                _json(record.metadata),
            ),
        )
        return record

    def get(self, certificate_id: str) -> AssuranceCertificate | None:
        row = self._one(
            "SELECT * FROM assurance_certificates WHERE certificate_id = ?",
            (certificate_id,),
        )
        return None if row is None else _certificate(row)

    def list_by_plan_version(self, plan_version_id: str) -> list[AssuranceCertificate]:
        return [
            _certificate(row)
            for row in self._all(
                "SELECT * FROM assurance_certificates WHERE plan_version_id = ? ORDER BY certificate_id",
                (plan_version_id,),
            )
        ]

    def revoke(
        self, certificate_id: str, *, revoked_at: Any, reason: str
    ) -> AssuranceCertificate:
        current = self.get(certificate_id)
        if current is None:
            raise KeyError(certificate_id)
        if current.revoked_at is not None:
            raise ValueError("certificate is already revoked")
        timestamp = utc_iso(revoked_at)
        self.connection.execute(
            "UPDATE assurance_certificates SET verification_status = 'REVOKED', release_eligibility = 'WITHHELD', revoked_at = ?, revocation_reason = ?, updated_at = ? WHERE certificate_id = ?",
            (timestamp, reason, timestamp, certificate_id),
        )
        result = self.get(certificate_id)
        assert result is not None
        return result


def _certificate_dependency(row: sqlite3.Row) -> CertificateDependency:
    return CertificateDependency(
        certificate_dependency_id=row["certificate_dependency_id"],
        certificate_id=row["certificate_id"],
        dependency_id=row["dependency_id"],
        dependency_hash=row["dependency_hash"],
        dependency_status_at_issue=row["dependency_status_at_issue"],
        source_version_at_issue=row["source_version_at_issue"],
        snapshot_id_at_issue=row["snapshot_id_at_issue"],
        is_critical=bool(row["is_critical"]),
        **_common(row),
    )


class CertificateDependencyRepository(_Repository[CertificateDependency]):
    def create(self, record: CertificateDependency) -> CertificateDependency:
        self.connection.execute(
            """INSERT INTO certificate_dependencies (certificate_dependency_id,certificate_id,dependency_id,dependency_hash,dependency_status_at_issue,source_version_at_issue,snapshot_id_at_issue,is_critical,schema_version,created_at,updated_at,source,provenance_json,metadata_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.certificate_dependency_id,
                record.certificate_id,
                record.dependency_id,
                record.dependency_hash,
                record.dependency_status_at_issue,
                record.source_version_at_issue,
                record.snapshot_id_at_issue,
                int(record.is_critical),
                record.schema_version,
                record.created_at,
                record.updated_at,
                record.source,
                _json(record.provenance),
                _json(record.metadata),
            ),
        )
        return record

    def get(self, certificate_dependency_id: str) -> CertificateDependency | None:
        row = self._one(
            "SELECT * FROM certificate_dependencies WHERE certificate_dependency_id = ?",
            (certificate_dependency_id,),
        )
        return None if row is None else _certificate_dependency(row)

    def list_by_certificate(self, certificate_id: str) -> list[CertificateDependency]:
        return [
            _certificate_dependency(row)
            for row in self._all(
                "SELECT * FROM certificate_dependencies WHERE certificate_id = ? ORDER BY dependency_id",
                (certificate_id,),
            )
        ]


def _cache(row: sqlite3.Row) -> VerificationCacheEntry:
    return VerificationCacheEntry(
        cache_entry_id=row["cache_entry_id"],
        certificate_id=row["certificate_id"],
        plan_version_id=row["plan_version_id"],
        action_id=row["action_id"],
        dependency_hash=row["dependency_hash"],
        verifier_name=row["verifier_name"],
        verifier_version=row["verifier_version"],
        policy_bundle_version=row["policy_bundle_version"],
        resource_bundle_hash=row["resource_bundle_hash"],
        verification_result=_load(row["verification_result_json"], {}),
        valid_until=row["valid_until"],
        cache_status=row["cache_status"],
        verification_target_type=row["verification_target_type"],
        semantic_fingerprint=row["semantic_fingerprint"],
        dependency_closure_hash=row["dependency_closure_hash"],
        snapshot_compatibility_hash=row["snapshot_compatibility_hash"],
        action_catalog_version=row["action_catalog_version"],
        confirmation_context_hash=row["confirmation_context_hash"],
        plan_ordering_context_hash=row["plan_ordering_context_hash"],
        semantic_cache_key=row["semantic_cache_key"],
        cache_entry_version=row["cache_entry_version"],
        source_certificate_hash=row["source_certificate_hash"],
        invalidation_reason=row["invalidation_reason"],
        invalidated_at=row["invalidated_at"],
        **_common(row),
    )


class VerificationCacheRepository(_Repository[VerificationCacheEntry]):
    def create(self, record: VerificationCacheEntry) -> VerificationCacheEntry:
        self.connection.execute(
            """INSERT INTO verification_cache_entries (cache_entry_id,certificate_id,plan_version_id,action_id,dependency_hash,verifier_name,verifier_version,policy_bundle_version,resource_bundle_hash,verification_result_json,valid_until,cache_status,schema_version,created_at,updated_at,source,provenance_json,metadata_json,verification_target_type,semantic_fingerprint,dependency_closure_hash,snapshot_compatibility_hash,action_catalog_version,confirmation_context_hash,plan_ordering_context_hash,semantic_cache_key,cache_entry_version,source_certificate_hash,invalidation_reason,invalidated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.cache_entry_id,
                record.certificate_id,
                record.plan_version_id,
                record.action_id,
                record.dependency_hash,
                record.verifier_name,
                record.verifier_version,
                record.policy_bundle_version,
                record.resource_bundle_hash,
                _json(record.verification_result),
                record.valid_until,
                record.cache_status,
                record.schema_version,
                record.created_at,
                record.updated_at,
                record.source,
                _json(record.provenance),
                _json(record.metadata),
                record.verification_target_type,
                record.semantic_fingerprint,
                record.dependency_closure_hash,
                record.snapshot_compatibility_hash,
                record.action_catalog_version,
                record.confirmation_context_hash,
                record.plan_ordering_context_hash,
                record.semantic_cache_key,
                record.cache_entry_version,
                record.source_certificate_hash,
                record.invalidation_reason,
                record.invalidated_at,
            ),
        )
        return record

    def get(self, cache_entry_id: str) -> VerificationCacheEntry | None:
        row = self._one(
            "SELECT * FROM verification_cache_entries WHERE cache_entry_id = ?",
            (cache_entry_id,),
        )
        return None if row is None else _cache(row)

    def get_by_semantic_key(
        self, semantic_cache_key: str
    ) -> VerificationCacheEntry | None:
        row = self._one(
            "SELECT * FROM verification_cache_entries WHERE semantic_cache_key = ?",
            (semantic_cache_key,),
        )
        return None if row is None else _cache(row)

    def invalidate(
        self,
        cache_entry_id: str,
        *,
        reason: str,
        invalidated_at: str,
    ) -> VerificationCacheEntry:
        current = self.get(cache_entry_id)
        if current is None:
            raise KeyError(cache_entry_id)
        if current.cache_status == "INVALIDATED":
            return current
        self.connection.execute(
            "UPDATE verification_cache_entries SET cache_status='INVALIDATED', invalidation_reason=?, invalidated_at=?, updated_at=? WHERE cache_entry_id=? AND cache_status != 'INVALIDATED'",
            (reason, invalidated_at, invalidated_at, cache_entry_id),
        )
        result = self.get(cache_entry_id)
        assert result is not None
        return result

    def get_by_cache_key(
        self, record: VerificationCacheEntry
    ) -> VerificationCacheEntry | None:
        row = self._one(
            "SELECT * FROM verification_cache_entries WHERE plan_version_id = ? AND action_id IS ? AND dependency_hash = ? AND verifier_name = ? AND verifier_version = ? AND policy_bundle_version = ? AND resource_bundle_hash = ?",
            (
                record.plan_version_id,
                record.action_id,
                record.dependency_hash,
                record.verifier_name,
                record.verifier_version,
                record.policy_bundle_version,
                record.resource_bundle_hash,
            ),
        )
        return None if row is None else _cache(row)


def _assurance_event(row: sqlite3.Row) -> AssuranceEvent:
    return AssuranceEvent(
        assurance_event_id=row["assurance_event_id"],
        scene_id=row["scene_id"],
        incident_id=row["incident_id"],
        plan_id=row["plan_id"],
        plan_version_id=row["plan_version_id"],
        certificate_id=row["certificate_id"],
        dependency_id=row["dependency_id"],
        event_type=row["event_type"],
        event_payload=_load(row["event_payload_json"], {}),
        triggered_by=row["triggered_by"],
        occurred_at=row["occurred_at"],
        **_common(row),
    )


class AssuranceEventRepository(_Repository[AssuranceEvent]):
    def create(self, record: AssuranceEvent) -> AssuranceEvent:
        self.connection.execute(
            """INSERT INTO assurance_events (assurance_event_id,scene_id,incident_id,plan_id,plan_version_id,certificate_id,dependency_id,event_type,event_payload_json,triggered_by,occurred_at,schema_version,created_at,updated_at,source,provenance_json,metadata_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.assurance_event_id,
                record.scene_id,
                record.incident_id,
                record.plan_id,
                record.plan_version_id,
                record.certificate_id,
                record.dependency_id,
                record.event_type,
                _json(record.event_payload),
                record.triggered_by,
                record.occurred_at,
                record.schema_version,
                record.created_at,
                record.updated_at,
                record.source,
                _json(record.provenance),
                _json(record.metadata),
            ),
        )
        return record

    def get(self, assurance_event_id: str) -> AssuranceEvent | None:
        row = self._one(
            "SELECT * FROM assurance_events WHERE assurance_event_id = ?",
            (assurance_event_id,),
        )
        return None if row is None else _assurance_event(row)

    def list_by_plan_version(self, plan_version_id: str) -> list[AssuranceEvent]:
        return [
            _assurance_event(row)
            for row in self._all(
                "SELECT * FROM assurance_events WHERE plan_version_id = ? ORDER BY occurred_at, assurance_event_id",
                (plan_version_id,),
            )
        ]


class ACTAHGraphSnapshotRepository(_Repository[ACTAHGraph]):
    """Immutable ACTAH graph snapshots in the existing assurance database."""

    def create(self, graph: ACTAHGraph) -> ACTAHGraph:
        fingerprint = graph.fingerprint()
        self.connection.execute(
            """INSERT INTO actah_graph_snapshots (graph_id,scene_id,incident_id,plan_id,plan_version_id,snapshot_id,graph_version,schema_version,fingerprint,source_bundle_hash,completeness_status,payload_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                graph.graph_id,
                graph.scene_id,
                graph.incident_id,
                graph.plan_id,
                graph.plan_version_id,
                graph.snapshot_id,
                graph.graph_version,
                graph.schema_version,
                fingerprint,
                graph.source_bundle_hash,
                graph.graph_completeness_status.value,
                graph.to_json(),
                graph.created_at,
            ),
        )
        return graph

    @staticmethod
    def _from_row(row: sqlite3.Row) -> ACTAHGraph:
        try:
            graph = ACTAHGraph.from_json(row["payload_json"])
        except Exception as exc:
            raise ACTAHPersistenceError(
                f"ACTAH graph payload is corrupted: {row['graph_id']}"
            ) from exc
        expected = graph.fingerprint()
        if expected != row["fingerprint"]:
            raise ACTAHPersistenceError(
                f"ACTAH graph fingerprint mismatch: {row['graph_id']}"
            )
        scalar_checks = {
            "graph_id": graph.graph_id,
            "scene_id": graph.scene_id,
            "incident_id": graph.incident_id,
            "plan_id": graph.plan_id,
            "plan_version_id": graph.plan_version_id,
            "snapshot_id": graph.snapshot_id,
            "graph_version": graph.graph_version,
            "schema_version": graph.schema_version,
            "source_bundle_hash": graph.source_bundle_hash,
            "completeness_status": graph.graph_completeness_status.value,
            "created_at": graph.created_at,
        }
        for column, actual in scalar_checks.items():
            if row[column] != actual:
                raise ACTAHPersistenceError(
                    f"ACTAH graph column/payload mismatch: {column}"
                )
        return graph

    def get(self, graph_id: str) -> ACTAHGraph | None:
        row = self._one(
            "SELECT * FROM actah_graph_snapshots WHERE graph_id = ?", (graph_id,)
        )
        return None if row is None else self._from_row(row)

    def get_by_fingerprint(self, fingerprint: str) -> ACTAHGraph | None:
        row = self._one(
            "SELECT * FROM actah_graph_snapshots WHERE fingerprint = ?", (fingerprint,)
        )
        return None if row is None else self._from_row(row)

    def list_by_plan_version(self, plan_version_id: str) -> list[ACTAHGraph]:
        return [
            self._from_row(row)
            for row in self._all(
                "SELECT * FROM actah_graph_snapshots WHERE plan_version_id = ? ORDER BY created_at, graph_id",
                (plan_version_id,),
            )
        ]


def _compilation_record(row: sqlite3.Row):
    from ..dependency.contracts import DependencyCompilationRecord

    return DependencyCompilationRecord(
        compilation_id=row["compilation_id"],
        plan_version_id=row["plan_version_id"],
        snapshot_id=row["snapshot_id"],
        compiler_name=row["compiler_name"],
        compiler_version=row["compiler_version"],
        config_hash=row["config_hash"],
        source_bundle_hash=row["source_bundle_hash"],
        compilation_hash=row["compilation_hash"],
        completeness_status=row["completeness_status"],
        completeness_report=_load(row["completeness_report_json"], {}),
        audit_manifest=_load(row["audit_manifest_json"], {}),
        created_at=row["created_at"],
        schema_version=row["schema_version"],
    )


class DependencyCompilationRepository(_Repository[Any]):
    def create(
        self, record: DependencyCompilationRecord
    ) -> DependencyCompilationRecord:
        self.connection.execute(
            """INSERT INTO dependency_compilation_runs (compilation_id,plan_version_id,snapshot_id,compiler_name,compiler_version,config_hash,source_bundle_hash,compilation_hash,completeness_status,completeness_report_json,audit_manifest_json,created_at,schema_version) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.compilation_id,
                record.plan_version_id,
                record.snapshot_id,
                record.compiler_name,
                record.compiler_version,
                record.config_hash,
                record.source_bundle_hash,
                record.compilation_hash,
                record.completeness_status,
                _json(record.completeness_report),
                _json(record.audit_manifest),
                record.created_at,
                record.schema_version,
            ),
        )
        return record

    def get(self, compilation_id: str) -> DependencyCompilationRecord | None:
        row = self._one(
            "SELECT * FROM dependency_compilation_runs WHERE compilation_id = ?",
            (compilation_id,),
        )
        return None if row is None else _compilation_record(row)

    def get_by_compilation_hash(
        self, compilation_hash: str
    ) -> DependencyCompilationRecord | None:
        row = self._one(
            "SELECT * FROM dependency_compilation_runs WHERE compilation_hash = ?",
            (compilation_hash,),
        )
        return None if row is None else _compilation_record(row)

    def list_by_plan_version(
        self, plan_version_id: str
    ) -> list[DependencyCompilationRecord]:
        return [
            _compilation_record(row)
            for row in self._all(
                "SELECT * FROM dependency_compilation_runs WHERE plan_version_id = ? ORDER BY created_at, compilation_id",
                (plan_version_id,),
            )
        ]


class DependencyCandidateRepository(_Repository[Any]):
    def create(
        self, compilation_id: str, candidate: DependencyCandidate
    ) -> DependencyCandidate:
        self.connection.execute(
            """INSERT INTO dependency_candidates (compilation_id,candidate_id,plan_version_id,candidate_status,dependency_type,relation_type,is_critical,payload_json) VALUES (?,?,?,?,?,?,?,?)""",
            (
                compilation_id,
                candidate.candidate_id,
                candidate.plan_version_id,
                candidate.candidate_status,
                candidate.dependency_type,
                candidate.relation_type,
                int(candidate.proposed_criticality == "CRITICAL"),
                candidate.to_json(),
            ),
        )
        return candidate

    @staticmethod
    def _from_row(row: sqlite3.Row):
        from ..dependency.contracts import DependencyCandidate
        from ..dependency.errors import DependencyPersistenceError

        try:
            candidate = DependencyCandidate.from_dict(_load(row["payload_json"], {}))
        except Exception as exc:
            raise DependencyPersistenceError(
                f"dependency candidate payload is corrupted: {row['candidate_id']}"
            ) from exc
        scalar_checks = {
            "candidate_id": candidate.candidate_id,
            "plan_version_id": candidate.plan_version_id,
            "candidate_status": candidate.candidate_status,
            "dependency_type": candidate.dependency_type,
            "relation_type": candidate.relation_type,
            "is_critical": int(candidate.proposed_criticality == "CRITICAL"),
        }
        for field, value in scalar_checks.items():
            if row[field] != value:
                raise DependencyPersistenceError(
                    f"dependency candidate column/payload mismatch: {field}"
                )
        return candidate

    def get(self, compilation_id: str, candidate_id: str) -> DependencyCandidate | None:
        row = self._one(
            "SELECT * FROM dependency_candidates WHERE compilation_id = ? AND candidate_id = ?",
            (compilation_id, candidate_id),
        )
        return None if row is None else self._from_row(row)

    def list_by_compilation(self, compilation_id: str) -> list[DependencyCandidate]:
        return [
            self._from_row(row)
            for row in self._all(
                "SELECT * FROM dependency_candidates WHERE compilation_id = ? ORDER BY candidate_id",
                (compilation_id,),
            )
        ]


def _invalidation_run(row: sqlite3.Row):
    from ..invalidation.contracts import InvalidationRunRecord

    return InvalidationRunRecord(
        propagation_run_id=row["propagation_run_id"],
        event_id=row["event_id"],
        event_type=row["event_type"],
        subject_type=row["subject_type"],
        subject_id=row["subject_id"],
        plan_version_id=row["plan_version_id"],
        graph_id_before=row["graph_id_before"],
        graph_id_after=row["graph_id_after"],
        graph_fingerprint_before=row["graph_fingerprint_before"],
        graph_fingerprint_after=row["graph_fingerprint_after"],
        dependency_compilation_hash=row["dependency_compilation_hash"],
        engine_name=row["engine_name"],
        engine_version=row["engine_version"],
        config_hash=row["config_hash"],
        event_payload=_load(row["event_payload_json"], {}),
        result_payload=_load(row["result_payload_json"], {}),
        release_before=bool(row["release_before"]),
        release_after=bool(row["release_after"]),
        propagation_hash=row["propagation_hash"],
        status=row["status"],
        created_at=row["created_at"],
        schema_version=row["schema_version"],
    )


class InvalidationRunRepository(_Repository[Any]):
    def create(self, record: InvalidationRunRecord) -> InvalidationRunRecord:
        self.connection.execute(
            """INSERT INTO invalidation_runs (propagation_run_id,event_id,event_type,subject_type,subject_id,plan_version_id,graph_id_before,graph_id_after,graph_fingerprint_before,graph_fingerprint_after,dependency_compilation_hash,engine_name,engine_version,config_hash,event_payload_json,result_payload_json,release_before,release_after,propagation_hash,status,created_at,schema_version) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.propagation_run_id,
                record.event_id,
                record.event_type,
                record.subject_type,
                record.subject_id,
                record.plan_version_id,
                record.graph_id_before,
                record.graph_id_after,
                record.graph_fingerprint_before,
                record.graph_fingerprint_after,
                record.dependency_compilation_hash,
                record.engine_name,
                record.engine_version,
                record.config_hash,
                _json(record.event_payload),
                _json(record.result_payload),
                int(record.release_before),
                int(record.release_after),
                record.propagation_hash,
                record.status,
                record.created_at,
                record.schema_version,
            ),
        )
        return record

    def latest_by_plan_version(
        self, plan_version_id: str
    ) -> InvalidationRunRecord | None:
        row = self._one(
            "SELECT * FROM invalidation_runs WHERE plan_version_id = ? "
            "ORDER BY created_at DESC, propagation_run_id DESC LIMIT 1",
            (plan_version_id,),
        )
        return None if row is None else _invalidation_run(row)

    def get(self, propagation_run_id: str):
        row = self._one(
            "SELECT * FROM invalidation_runs WHERE propagation_run_id = ?",
            (propagation_run_id,),
        )
        return None if row is None else _invalidation_run(row)

    def get_by_identity(
        self,
        *,
        event_id: str,
        plan_version_id: str,
        graph_fingerprint_before: str,
        engine_version: str,
        config_hash: str,
    ):
        row = self._one(
            "SELECT * FROM invalidation_runs WHERE event_id=? AND plan_version_id=? AND graph_fingerprint_before=? AND engine_version=? AND config_hash=?",
            (
                event_id,
                plan_version_id,
                graph_fingerprint_before,
                engine_version,
                config_hash,
            ),
        )
        return None if row is None else _invalidation_run(row)

    def list_by_plan_version(self, plan_version_id: str):
        return [
            _invalidation_run(row)
            for row in self._all(
                "SELECT * FROM invalidation_runs WHERE plan_version_id=? ORDER BY created_at,propagation_run_id",
                (plan_version_id,),
            )
        ]

    def current_release_eligibility(self, plan_version_id: str) -> bool | None:
        row = self._one(
            "SELECT release_after FROM invalidation_runs WHERE plan_version_id=? ORDER BY created_at DESC,propagation_run_id DESC LIMIT 1",
            (plan_version_id,),
        )
        return None if row is None else bool(row["release_after"])


def _invalidation_change(row: sqlite3.Row):
    from ..invalidation.contracts import InvalidationObjectChangeRecord

    return InvalidationObjectChangeRecord(
        change_id=row["change_id"],
        propagation_run_id=row["propagation_run_id"],
        object_id=row["object_id"],
        object_type=row["object_type"],
        previous_status=row["previous_status"],
        new_status=row["new_status"],
        reason_code=row["reason_code"],
        parent_cause_ids=tuple(_load(row["parent_cause_ids_json"], [])),
        payload=_load(row["payload_json"], {}),
        created_at=row["created_at"],
        schema_version=row["schema_version"],
    )


class InvalidationObjectChangeRepository(_Repository[Any]):
    def create(
        self, record: InvalidationObjectChangeRecord
    ) -> InvalidationObjectChangeRecord:
        self.connection.execute(
            """INSERT INTO invalidation_object_changes (change_id,propagation_run_id,object_id,object_type,previous_status,new_status,reason_code,parent_cause_ids_json,payload_json,created_at,schema_version) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.change_id,
                record.propagation_run_id,
                record.object_id,
                record.object_type,
                record.previous_status,
                record.new_status,
                record.reason_code,
                _json(record.parent_cause_ids),
                _json(record.payload),
                record.created_at,
                record.schema_version,
            ),
        )
        return record

    def list_by_run(self, propagation_run_id: str):
        return [
            _invalidation_change(row)
            for row in self._all(
                "SELECT * FROM invalidation_object_changes WHERE propagation_run_id=? ORDER BY object_type,object_id",
                (propagation_run_id,),
            )
        ]


def _revocation_record(row: sqlite3.Row):
    from ..invalidation.contracts import CertificateRevocationRecord

    return CertificateRevocationRecord(
        revocation_id=row["revocation_id"],
        propagation_run_id=row["propagation_run_id"],
        certificate_id=row["certificate_id"],
        event_id=row["event_id"],
        reason_codes=tuple(_load(row["reason_codes_json"], [])),
        revoked_at=row["revoked_at"],
        previous_release_eligibility=row["previous_release_eligibility"],
        schema_version=row["schema_version"],
    )


class CertificateRevocationRepository(_Repository[Any]):
    def create(
        self, record: CertificateRevocationRecord
    ) -> CertificateRevocationRecord:
        self.connection.execute(
            """INSERT INTO certificate_revocations (revocation_id,propagation_run_id,certificate_id,event_id,reason_codes_json,revoked_at,previous_release_eligibility,schema_version) VALUES (?,?,?,?,?,?,?,?)""",
            (
                record.revocation_id,
                record.propagation_run_id,
                record.certificate_id,
                record.event_id,
                _json(record.reason_codes),
                record.revoked_at,
                record.previous_release_eligibility,
                record.schema_version,
            ),
        )
        return record

    def list_by_run(self, propagation_run_id: str):
        return [
            _revocation_record(row)
            for row in self._all(
                "SELECT * FROM certificate_revocations WHERE propagation_run_id=? ORDER BY certificate_id",
                (propagation_run_id,),
            )
        ]


def _mode_selection_run(row: sqlite3.Row):
    from ..mode_selection.contracts import ModeSelectionRunRecord

    return ModeSelectionRunRecord(
        mode_selection_run_id=row["mode_selection_run_id"],
        decision_id=row["decision_id"],
        plan_version_id=row["plan_version_id"],
        event_id=row["event_id"],
        propagation_run_id=row["propagation_run_id"],
        graph_fingerprint=row["graph_fingerprint"],
        propagation_hash=row["propagation_hash"],
        selected_mode=row["selected_mode"],
        decision_status=row["decision_status"],
        reason_codes=tuple(_load(row["reason_codes_json"], [])),
        cut_analysis_hash=row["cut_analysis_hash"],
        dominator_analysis_hash=row["dominator_analysis_hash"],
        local_feasibility_hash=row["local_feasibility_hash"],
        decision_hash=row["decision_hash"],
        selector_name=row["selector_name"],
        selector_version=row["selector_version"],
        config_hash=row["config_hash"],
        result_payload=_load(row["result_payload_json"], {}),
        created_at=row["created_at"],
        schema_version=row["schema_version"],
    )


class ModeSelectionRunRepository(_Repository[Any]):
    def create(self, record: "ModeSelectionRunRecord"):
        self.connection.execute(
            """INSERT INTO mode_selection_runs (mode_selection_run_id,decision_id,plan_version_id,event_id,propagation_run_id,graph_fingerprint,propagation_hash,selected_mode,decision_status,reason_codes_json,cut_analysis_hash,dominator_analysis_hash,local_feasibility_hash,decision_hash,selector_name,selector_version,config_hash,result_payload_json,created_at,schema_version) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.mode_selection_run_id,
                record.decision_id,
                record.plan_version_id,
                record.event_id,
                record.propagation_run_id,
                record.graph_fingerprint,
                record.propagation_hash,
                record.selected_mode,
                record.decision_status,
                _json(record.reason_codes),
                record.cut_analysis_hash,
                record.dominator_analysis_hash,
                record.local_feasibility_hash,
                record.decision_hash,
                record.selector_name,
                record.selector_version,
                record.config_hash,
                _json(record.result_payload),
                record.created_at,
                record.schema_version,
            ),
        )
        return record

    def get(self, mode_selection_run_id: str):
        row = self._one(
            "SELECT * FROM mode_selection_runs WHERE mode_selection_run_id=?",
            (mode_selection_run_id,),
        )
        return None if row is None else _mode_selection_run(row)

    def get_by_identity(
        self,
        *,
        propagation_run_id: str,
        graph_fingerprint: str,
        selector_version: str,
        config_hash: str,
    ):
        row = self._one(
            "SELECT * FROM mode_selection_runs WHERE propagation_run_id=? AND graph_fingerprint=? AND selector_version=? AND config_hash=?",
            (
                propagation_run_id,
                graph_fingerprint,
                selector_version,
                config_hash,
            ),
        )
        return None if row is None else _mode_selection_run(row)

    def list_by_plan_version(self, plan_version_id: str):
        return [
            _mode_selection_run(row)
            for row in self._all(
                "SELECT * FROM mode_selection_runs WHERE plan_version_id=? ORDER BY created_at,mode_selection_run_id",
                (plan_version_id,),
            )
        ]


class ModeDecisionRepository(_Repository[Any]):
    def create(
        self,
        *,
        mode_selection_run_id: str,
        decision: "AssuranceModeDecision",
    ):
        self.connection.execute(
            """INSERT INTO mode_decisions (decision_id,mode_selection_run_id,plan_version_id,event_id,propagation_run_id,selected_mode,decision_status,reason_codes_json,decision_trace_json,decision_payload_json,decision_hash,created_at,schema_version) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                decision.decision_id,
                mode_selection_run_id,
                decision.plan_version_id,
                decision.event_id,
                decision.propagation_run_id,
                decision.selected_mode,
                decision.decision_status,
                _json(decision.reason_codes),
                _json([item.to_dict() for item in decision.decision_trace]),
                _json(decision.to_dict()),
                decision.decision_hash,
                decision.created_at,
                decision.schema_version,
            ),
        )
        return decision

    def get(self, decision_id: str):
        from ..mode_selection.contracts import AssuranceModeDecision

        row = self._one(
            "SELECT decision_payload_json FROM mode_decisions WHERE decision_id=?",
            (decision_id,),
        )
        return (
            None
            if row is None
            else AssuranceModeDecision.from_dict(
                _load(row["decision_payload_json"], {})
            )
        )


class MARPProblemRepository(_Repository[Any]):
    def create(self, problem: "MARPProblem"):
        self.connection.execute(
            """INSERT INTO marp_problems (problem_id,original_plan_version_id,mode_decision_id,mode,problem_hash,cost_config_hash,completeness_status,payload_json,created_at,schema_version) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                problem.problem_id,
                problem.original_plan_version_id,
                problem.mode_decision_id,
                problem.mode,
                problem.problem_hash,
                problem.cost_config_hash,
                problem.completeness_status,
                _json(problem.to_dict()),
                problem.created_at,
                problem.schema_version,
            ),
        )
        return problem

    def get(self, problem_id: str):
        from ..repair.contracts import MARPProblem

        row = self._one(
            "SELECT payload_json FROM marp_problems WHERE problem_id=?",
            (problem_id,),
        )
        return (
            None
            if row is None
            else MARPProblem.from_dict(_load(row["payload_json"], {}))
        )

    def get_by_hash(self, problem_hash: str):
        from ..repair.contracts import MARPProblem

        row = self._one(
            "SELECT payload_json FROM marp_problems WHERE problem_hash=?",
            (problem_hash,),
        )
        return (
            None
            if row is None
            else MARPProblem.from_dict(_load(row["payload_json"], {}))
        )


class RepairRunRepository(_Repository[dict[str, Any]]):
    def create(self, record: dict[str, Any]):
        self.connection.execute(
            """INSERT INTO repair_runs (repair_run_id,problem_id,mode_decision_id,original_plan_version_id,new_plan_version_id,solver_type,solver_version,config_hash,problem_hash,solution_hash,status,objective_breakdown_json,hard_constraint_status,candidate_count,verification_status,safety_status,hitl_status,final_gate_status,fallback_used,result_payload_json,created_at,schema_version) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record["repair_run_id"],
                record["problem_id"],
                record["mode_decision_id"],
                record["original_plan_version_id"],
                record.get("new_plan_version_id"),
                record["solver_type"],
                record["solver_version"],
                record["config_hash"],
                record["problem_hash"],
                record["solution_hash"],
                record["status"],
                _json(record.get("objective_breakdown", {})),
                record["hard_constraint_status"],
                int(record.get("candidate_count", 0)),
                record["verification_status"],
                record["safety_status"],
                record["hitl_status"],
                record["final_gate_status"],
                int(bool(record.get("fallback_used"))),
                _json(record["result_payload"]),
                record["created_at"],
                record.get("schema_version", "a-cham-repair-run-v1"),
            ),
        )
        return record

    def get(self, repair_run_id: str):
        row = self._one(
            "SELECT * FROM repair_runs WHERE repair_run_id=?", (repair_run_id,)
        )
        if row is None:
            return None
        result = dict(row)
        for field in ("objective_breakdown_json", "result_payload_json"):
            result[field.removesuffix("_json")] = _load(result.pop(field), {})
        result["fallback_used"] = bool(result["fallback_used"])
        return result

    def get_by_identity(
        self,
        *,
        problem_id: str,
        solver_type: str,
        solver_version: str,
        config_hash: str,
    ):
        row = self._one(
            "SELECT repair_run_id FROM repair_runs WHERE problem_id=? AND solver_type=? AND solver_version=? AND config_hash=?",
            (problem_id, solver_type, solver_version, config_hash),
        )
        return None if row is None else self.get(row["repair_run_id"])


class RepairCandidateRepository(_Repository[dict[str, Any]]):
    def create(self, record: dict[str, Any]):
        self.connection.execute(
            """INSERT INTO repair_candidates (candidate_id,repair_run_id,source,status,objective_breakdown_json,candidate_plan_json,candidate_hash,created_at) VALUES (?,?,?,?,?,?,?,?)""",
            (
                record["candidate_id"],
                record["repair_run_id"],
                record["source"],
                record["status"],
                _json(record.get("objective_breakdown", {})),
                _json(record.get("candidate_plan")),
                record["candidate_hash"],
                record["created_at"],
            ),
        )
        return record

    def list_by_run(self, repair_run_id: str):
        return [
            dict(row)
            for row in self._all(
                "SELECT * FROM repair_candidates WHERE repair_run_id=? ORDER BY candidate_id",
                (repair_run_id,),
            )
        ]


class RepairSolutionRepository(_Repository[Any]):
    def create(self, repair_run_id: str, solution: "MARPSolution"):
        self.connection.execute(
            """INSERT INTO repair_solutions (solution_id,repair_run_id,problem_id,solver_type,status,objective_value,solution_hash,solution_payload_json,created_at) VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                solution.solution_id,
                repair_run_id,
                solution.problem_id,
                solution.solver_type,
                solution.status,
                solution.objective_value,
                solution.solution_hash,
                _json(solution.to_dict()),
                solution.created_at,
            ),
        )
        return solution

    def list_by_run(self, repair_run_id: str):
        from ..repair.contracts import MARPSolution

        return [
            MARPSolution.from_dict(_load(row["solution_payload_json"], {}))
            for row in self._all(
                "SELECT solution_payload_json FROM repair_solutions WHERE repair_run_id=? ORDER BY solution_id",
                (repair_run_id,),
            )
        ]


class RepairVerificationRepository(_Repository[dict[str, Any]]):
    def create(self, repair_run_id: str, verification: Any, *, created_at: str):
        verification_id = f"RVERIFY_{verification.verification_hash[:24].upper()}"
        self.connection.execute(
            """INSERT INTO repair_verification_results (verification_id,repair_run_id,candidate_id,escp_status,safety_status,hitl_status,final_gate_status,accepted,verification_hash,result_payload_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                verification_id,
                repair_run_id,
                verification.candidate_id,
                verification.escp_status,
                verification.safety_status,
                verification.hitl_status,
                verification.final_gate_status,
                int(verification.accepted),
                verification.verification_hash,
                _json(verification.to_dict()),
                created_at,
            ),
        )
        return verification_id

    def list_by_run(self, repair_run_id: str):
        return [
            _load(row["result_payload_json"], {})
            for row in self._all(
                "SELECT result_payload_json FROM repair_verification_results WHERE repair_run_id=? ORDER BY verification_id",
                (repair_run_id,),
            )
        ]

    def get_by_run(self, mode_selection_run_id: str):
        from ..mode_selection.contracts import AssuranceModeDecision

        row = self._one(
            "SELECT decision_payload_json FROM mode_decisions WHERE mode_selection_run_id=?",
            (mode_selection_run_id,),
        )
        return (
            None
            if row is None
            else AssuranceModeDecision.from_dict(
                _load(row["decision_payload_json"], {})
            )
        )


class ReverificationRunRepository(_Repository[Any]):
    def create(
        self,
        *,
        record: Any,
        diff: Any,
        scope: Any,
        reuse_decisions: tuple[Any, ...],
        cache_decisions: tuple[Any, ...],
        incremental_result: Any,
        full_result: Any,
        equivalence: Any,
    ) -> Any:
        self.connection.execute(
            """INSERT INTO semantic_diffs (diff_id,old_plan_version_id,new_plan_version_id,old_graph_fingerprint,new_graph_fingerprint,semantic_diff_hash,diff_complete,payload_json,created_at,schema_version) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                diff.diff_id,
                diff.old_plan_version_id,
                diff.new_plan_version_id,
                diff.old_graph_fingerprint,
                diff.new_graph_fingerprint,
                diff.semantic_diff_hash,
                int(diff.diff_complete),
                _json(diff.to_dict()),
                diff.created_at,
                diff.schema_version,
            ),
        )
        self.connection.execute(
            """INSERT INTO reverification_scopes (scope_id,diff_id,old_plan_version_id,new_plan_version_id,scope_hash,scope_complete,full_fallback_required,payload_json,created_at,schema_version) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                scope.scope_id,
                diff.diff_id,
                scope.old_plan_version_id,
                scope.new_plan_version_id,
                scope.scope_hash,
                int(scope.scope_complete),
                int(scope.full_fallback_required),
                _json(scope.to_dict()),
                record.created_at,
                scope.schema_version,
            ),
        )
        self.connection.execute(
            """INSERT INTO reverification_runs (run_id,old_plan_version_id,new_plan_version_id,diff_id,scope_id,semantic_diff_hash,scope_hash,graph_fingerprint_old,graph_fingerprint_new,dependency_hash_old,dependency_hash_new,cache_hits,cache_misses,cache_rejections,preserved_certificate_ids_json,source_certificate_ids_json,new_certificate_ids_json,reverified_object_ids_json,full_fallback_used,incremental_verdict,full_verdict,equivalent,unsafe_acceptance,selector_version,executor_version,reuse_policy_version,config_hash,result_payload_json,created_at,schema_version) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                record.run_id,
                record.old_plan_version_id,
                record.new_plan_version_id,
                diff.diff_id,
                scope.scope_id,
                record.semantic_diff_hash,
                record.scope_hash,
                record.graph_fingerprint_old,
                record.graph_fingerprint_new,
                record.dependency_hash_old,
                record.dependency_hash_new,
                record.cache_hits,
                record.cache_misses,
                record.cache_rejections,
                _json(record.preserved_certificate_ids),
                _json(record.source_certificate_ids),
                _json(record.new_certificate_ids),
                _json(record.reverified_object_ids),
                int(record.full_fallback_used),
                record.incremental_verdict,
                record.full_verdict,
                int(record.equivalent),
                int(record.unsafe_acceptance),
                record.selector_version,
                record.executor_version,
                record.reuse_policy_version,
                record.config_hash,
                _json(record.result_payload),
                record.created_at,
                record.schema_version,
            ),
        )
        for decision in reuse_decisions:
            self.connection.execute(
                """INSERT INTO certificate_reuse_decisions (decision_id,run_id,source_certificate_id,source_plan_version_id,target_plan_version_id,target_action_id,decision,reuse_type,decision_hash,payload_json,created_at,schema_version) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    decision.decision_id,
                    record.run_id,
                    decision.source_certificate_id,
                    decision.source_plan_version_id,
                    decision.target_plan_version_id,
                    decision.target_action_id,
                    decision.decision.value,
                    decision.reuse_type.value,
                    decision.decision_hash,
                    _json(decision.to_dict()),
                    decision.created_at,
                    decision.schema_version,
                ),
            )
        for index, decision in enumerate(cache_decisions):
            identity = stable_hash(
                {
                    "run_id": record.run_id,
                    "index": index,
                    "cache_key_hash": decision.cache_key_hash,
                    "state": decision.state,
                }
            )
            self.connection.execute(
                """INSERT INTO verification_cache_decisions (cache_decision_id,run_id,cache_entry_id,cache_key_hash,raw_cache_hit,accepted_cache_hit,rejected_cache_hit,cache_miss,state,rejection_reason,payload_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    f"CACHEDEC_{identity[:24].upper()}",
                    record.run_id,
                    decision.cache_entry_id,
                    decision.cache_key_hash,
                    int(decision.raw_cache_hit),
                    int(decision.accepted_cache_hit),
                    int(decision.rejected_cache_hit),
                    int(decision.cache_miss),
                    decision.state,
                    decision.rejection_reason,
                    _json(decision.to_dict()),
                    record.created_at,
                ),
            )
        self.connection.execute(
            """INSERT INTO incremental_verification_results (run_id,result_hash,verdict,release_eligibility,payload_json,created_at,schema_version) VALUES (?,?,?,?,?,?,?)""",
            (
                record.run_id,
                incremental_result.result_hash,
                incremental_result.incremental_verdict,
                int(incremental_result.release_eligibility),
                _json(incremental_result.to_dict()),
                record.created_at,
                incremental_result.schema_version,
            ),
        )
        self.connection.execute(
            """INSERT INTO equivalence_results (equivalence_hash,run_id,incremental_result_hash,full_result_hash,equivalent,critical_verdict_equivalent,unsafe_incremental_acceptance,payload_json,created_at,schema_version) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                equivalence.equivalence_hash,
                record.run_id,
                incremental_result.result_hash,
                full_result.result_hash,
                int(equivalence.equivalent),
                int(equivalence.critical_verdict_equivalent),
                int(equivalence.unsafe_incremental_acceptance),
                _json(equivalence.to_dict()),
                record.created_at,
                equivalence.schema_version,
            ),
        )
        return record

    def get(self, run_id: str) -> dict[str, Any] | None:
        row = self._one("SELECT * FROM reverification_runs WHERE run_id=?", (run_id,))
        if row is None:
            return None
        payload = dict(row)
        for field, default in (
            ("preserved_certificate_ids_json", []),
            ("source_certificate_ids_json", []),
            ("new_certificate_ids_json", []),
            ("reverified_object_ids_json", []),
            ("result_payload_json", {}),
        ):
            payload[field.removesuffix("_json")] = _load(payload.pop(field), default)
        return payload

    def get_by_identity(
        self,
        *,
        old_plan_version_id: str,
        new_plan_version_id: str,
        semantic_diff_hash: str,
        scope_hash: str,
        executor_version: str,
        reuse_policy_version: str,
        config_hash: str,
    ) -> dict[str, Any] | None:
        row = self._one(
            "SELECT run_id FROM reverification_runs WHERE old_plan_version_id=? AND new_plan_version_id=? AND semantic_diff_hash=? AND scope_hash=? AND executor_version=? AND reuse_policy_version=? AND config_hash=?",
            (
                old_plan_version_id,
                new_plan_version_id,
                semantic_diff_hash,
                scope_hash,
                executor_version,
                reuse_policy_version,
                config_hash,
            ),
        )
        return None if row is None else self.get(row["run_id"])


__all__ = [
    "ACTAHGraphSnapshotRepository",
    "AssuranceCertificateRepository",
    "AssuranceEventRepository",
    "CertificateDependencyRepository",
    "DependencyCandidateRepository",
    "DependencyCompilationRepository",
    "InvalidationObjectChangeRepository",
    "InvalidationRunRepository",
    "ModeDecisionRepository",
    "ModeSelectionRunRepository",
    "MARPProblemRepository",
    "PlanDependencyRepository",
    "PlanVersionRepository",
    "RepairCandidateRepository",
    "RepairRunRepository",
    "RepairSolutionRepository",
    "RepairVerificationRepository",
    "ReverificationRunRepository",
    "StateDeltaRepository",
    "StateEventRepository",
    "StateSnapshotRepository",
    "VerificationCacheRepository",
]
