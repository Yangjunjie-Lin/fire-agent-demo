"""Transactional persistence closure for one invalidation event."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Sequence

from ..adapters.plan_adapter import deterministic_id
from ..contracts import (
    ASSURANCE_EVENT_SCHEMA_VERSION,
    AssuranceCertificate,
    AssuranceEvent,
    CertificateDependency,
    PlanDependency,
    PlanVersion,
)
from ..contracts.common import stable_hash, utc_iso
from ..dependency.contracts import DependencyCompletenessReport
from ..graph import ACTAHGraph
from ..storage import (
    ACTAHGraphSnapshotRepository,
    AssuranceCertificateRepository,
    AssuranceEventRepository,
    CertificateRevocationRepository,
    InvalidationObjectChangeRepository,
    InvalidationRunRepository,
    assurance_transaction,
)
from .config import InvalidationConfig
from .contracts import (
    OBJECT_CHANGE_SCHEMA_VERSION,
    REVOCATION_RECORD_SCHEMA_VERSION,
    CertificateRevocationRecord,
    InvalidationObjectChangeRecord,
    InvalidationPropagationResult,
    InvalidationRunRecord,
)
from .engine import InvalidationPropagationEngine
from .revocation import CertificateRevocationService


@dataclass(frozen=True, slots=True)
class InvalidationPersistenceResult:
    propagation: InvalidationPropagationResult | None
    run_record: InvalidationRunRecord
    graph_after: ACTAHGraph
    revoked_certificates: tuple[AssuranceCertificate, ...]
    assurance_events: tuple[AssuranceEvent, ...]
    already_exists: bool
    dry_run: bool


class InvalidationPersistenceError(RuntimeError):
    pass


class InvalidationService:
    def __init__(
        self,
        connection,
        *,
        clock: Callable[[], Any],
        config: InvalidationConfig | None = None,
        failure_hook: Callable[[str], None] | None = None,
    ) -> None:
        self.connection = connection
        self.clock = clock
        self.config = config or InvalidationConfig()
        self.failure_hook = failure_hook

    def _checkpoint(self, name: str) -> None:
        if self.failure_hook:
            self.failure_hook(name)

    def _event(
        self,
        *,
        propagation: InvalidationPropagationResult,
        plan: PlanVersion,
        event_type: str,
        payload: dict[str, Any],
        occurred_at: str,
        dependency_id: str | None = None,
        certificate_id: str | None = None,
    ) -> AssuranceEvent:
        identity = {
            "run": propagation.propagation_run_id,
            "type": event_type,
            "dependency": dependency_id,
            "certificate": certificate_id,
            "payload": payload,
        }
        return AssuranceEvent(
            assurance_event_id=deterministic_id("AEVENT", identity),
            scene_id=plan.scene_id,
            incident_id=plan.incident_id,
            plan_id=plan.plan_id,
            plan_version_id=plan.plan_version_id,
            certificate_id=certificate_id,
            dependency_id=dependency_id,
            event_type=event_type,
            event_payload=payload,
            triggered_by="canonical_a_cham_invalidation_engine",
            occurred_at=occurred_at,
            schema_version=ASSURANCE_EVENT_SCHEMA_VERSION,
            created_at=occurred_at,
            updated_at=occurred_at,
            source="canonical_a_cham_invalidation_engine",
            provenance={
                "propagation_run_id": propagation.propagation_run_id,
                "change_event_id": propagation.event.event_id,
            },
            metadata={},
        )

    def _assurance_events(
        self,
        propagation: InvalidationPropagationResult,
        plan: PlanVersion,
        now: str,
    ) -> tuple[AssuranceEvent, ...]:
        events = [
            self._event(
                propagation=propagation,
                plan=plan,
                event_type="INVALIDATION_RUN_STARTED",
                payload={"event_id": propagation.event.event_id},
                occurred_at=now,
            ),
            self._event(
                propagation=propagation,
                plan=plan,
                event_type=(
                    "EVENT_ADMITTED"
                    if propagation.admission_result.admitted
                    else "EVENT_REJECTED"
                ),
                payload=propagation.admission_result.to_dict(),
                occurred_at=now,
            ),
        ]
        status_events = {
            "INVALID": "DEPENDENCY_INVALIDATED",
            "UNKNOWN": "DEPENDENCY_MARKED_UNKNOWN",
            "CONFLICTED": "DEPENDENCY_MARKED_CONFLICTED",
        }
        for (
            dependency_id
        ) in propagation.direct_invalidation_result.matched_dependency_ids:
            status = propagation.direct_invalidation_result.new_status_by_object.get(
                dependency_id
            )
            if status in status_events:
                events.append(
                    self._event(
                        propagation=propagation,
                        plan=plan,
                        event_type=status_events[status],
                        payload={"new_status": status},
                        occurred_at=now,
                        dependency_id=dependency_id,
                    )
                )
        for group_id in propagation.invalidated_logical_group_ids:
            events.append(
                self._event(
                    propagation=propagation,
                    plan=plan,
                    event_type="LOGICAL_GROUP_REEVALUATED",
                    payload={"logical_group_id": group_id, "new_status": "INVALID"},
                    occurred_at=now,
                )
            )
        for obligation_id in propagation.invalidated_obligation_ids:
            events.append(
                self._event(
                    propagation=propagation,
                    plan=plan,
                    event_type="OBLIGATION_INVALIDATED",
                    payload={"obligation_id": obligation_id},
                    occurred_at=now,
                )
            )
        for action_id in propagation.affected_action_ids:
            events.append(
                self._event(
                    propagation=propagation,
                    plan=plan,
                    event_type="ACTION_AFFECTED",
                    payload={"action_id": action_id},
                    occurred_at=now,
                )
            )
        for step_id in (
            *propagation.affected_plan_step_ids,
            *propagation.affected_downstream_step_ids,
        ):
            events.append(
                self._event(
                    propagation=propagation,
                    plan=plan,
                    event_type="PLAN_STEP_AFFECTED",
                    payload={"plan_step_id": step_id},
                    occurred_at=now,
                )
            )
        for certificate_id, disposition in propagation.certificate_dispositions.items():
            event_type = {
                "REVOKE": "CERTIFICATE_REVOKED",
                "PRESERVE": "CERTIFICATE_PRESERVED",
                "RECHECK_REQUIRED": "CERTIFICATE_RECHECK_REQUIRED",
            }.get(disposition)
            if event_type:
                events.append(
                    self._event(
                        propagation=propagation,
                        plan=plan,
                        event_type=event_type,
                        payload={"disposition": disposition},
                        occurred_at=now,
                        certificate_id=certificate_id,
                    )
                )
        if (
            propagation.release_eligibility_changed
            and not propagation.plan_release_eligibility_after
        ):
            events.append(
                self._event(
                    propagation=propagation,
                    plan=plan,
                    event_type="PLAN_RELEASE_REVOKED",
                    payload={"release_before": True, "release_after": False},
                    occurred_at=now,
                )
            )
        events.append(
            self._event(
                propagation=propagation,
                plan=plan,
                event_type="INVALIDATION_RUN_COMPLETED",
                payload={
                    "status": propagation.status,
                    "propagation_hash": propagation.propagation_hash,
                },
                occurred_at=now,
            )
        )
        return tuple(events)

    def current_release_eligibility(self, plan_version_id: str) -> bool:
        """Return current lifecycle eligibility without rewriting historical gates."""

        latest = InvalidationRunRepository(self.connection).latest_by_plan_version(
            plan_version_id
        )
        if latest is not None:
            return latest.release_after
        plan_certificates = (
            item
            for item in AssuranceCertificateRepository(
                self.connection
            ).list_by_plan_version(plan_version_id)
            if item.certificate_type == "PLAN"
        )
        return any(
            item.verification_status == "VERIFIED"
            and item.release_eligibility == "ELIGIBLE"
            and item.revoked_at is None
            for item in plan_certificates
        )

    def propagate_and_persist(
        self,
        *,
        event,
        graph: ACTAHGraph,
        plan_version: PlanVersion,
        dependencies: Sequence[PlanDependency],
        certificates: Sequence[AssuranceCertificate],
        certificate_dependencies: Sequence[CertificateDependency],
        completeness_report: DependencyCompletenessReport,
        dependency_compilation_hash: str,
        dry_run: bool = False,
    ) -> InvalidationPersistenceResult:
        now = utc_iso(self.clock())
        run_repository = InvalidationRunRepository(self.connection)
        existing = run_repository.get_by_identity(
            event_id=event.event_id,
            plan_version_id=plan_version.plan_version_id,
            graph_fingerprint_before=graph.fingerprint(),
            engine_version=self.config.engine_version,
            config_hash=self.config.config_hash(),
        )
        if existing is not None:
            stored_graph = ACTAHGraphSnapshotRepository(self.connection).get(
                existing.graph_id_after
            )
            if stored_graph is None:
                raise InvalidationPersistenceError(
                    "existing invalidation run is missing graph_after"
                )
            revoked_ids = set(
                existing.result_payload.get("revoked_certificate_ids", ())
            )
            run_events = tuple(
                item
                for item in AssuranceEventRepository(
                    self.connection
                ).list_by_plan_version(plan_version.plan_version_id)
                if item.provenance.get("propagation_run_id")
                == existing.propagation_run_id
            )
            return InvalidationPersistenceResult(
                propagation=None,
                run_record=existing,
                graph_after=stored_graph,
                revoked_certificates=tuple(
                    item
                    for item in AssuranceCertificateRepository(
                        self.connection
                    ).list_by_plan_version(plan_version.plan_version_id)
                    if item.certificate_id in revoked_ids
                ),
                assurance_events=run_events,
                already_exists=True,
                dry_run=dry_run,
            )
        prior_events = tuple(
            event.__class__.from_dict(item.event_payload)
            for item in run_repository.list_by_plan_version(
                plan_version.plan_version_id
            )
        )
        propagation = InvalidationPropagationEngine(self.config).propagate(
            event=event,
            graph=graph,
            plan_version=plan_version,
            dependencies=dependencies,
            certificates=certificates,
            certificate_dependencies=certificate_dependencies,
            completeness_report=completeness_report,
            at_time=now,
            prior_events=prior_events,
        )
        validation = propagation.graph_after.validate(at_time=now)
        if validation.errors:
            raise InvalidationPersistenceError(
                "invalidated ACTAH failed validation: "
                + ",".join(validation.error_codes)
            )
        record = InvalidationRunRecord(
            propagation_run_id=propagation.propagation_run_id,
            event_id=event.event_id,
            event_type=event.event_type,
            subject_type=event.subject_type,
            subject_id=event.subject_id,
            plan_version_id=plan_version.plan_version_id,
            graph_id_before=graph.graph_id,
            graph_id_after=propagation.graph_after.graph_id,
            graph_fingerprint_before=graph.fingerprint(),
            graph_fingerprint_after=propagation.graph_after.fingerprint(),
            dependency_compilation_hash=dependency_compilation_hash,
            engine_name=self.config.engine_name,
            engine_version=self.config.engine_version,
            config_hash=self.config.config_hash(),
            event_payload=event.to_dict(),
            result_payload=propagation.to_dict(),
            release_before=propagation.plan_release_eligibility_before,
            release_after=propagation.plan_release_eligibility_after,
            propagation_hash=propagation.propagation_hash,
            status=propagation.status,
            created_at=now,
        )
        events = self._assurance_events(propagation, plan_version, now)
        if dry_run:
            return InvalidationPersistenceResult(
                propagation=propagation,
                run_record=record,
                graph_after=propagation.graph_after,
                revoked_certificates=(),
                assurance_events=events,
                already_exists=False,
                dry_run=True,
            )
        revoked_records = []
        try:
            with assurance_transaction(self.connection):
                graph_repository = ACTAHGraphSnapshotRepository(self.connection)
                if graph_repository.get(propagation.graph_after.graph_id) is None:
                    graph_repository.create(propagation.graph_after)
                self._checkpoint("graph")
                run_repository.create(record)
                change_repository = InvalidationObjectChangeRepository(self.connection)
                for change in propagation.object_status_changes:
                    change_repository.create(
                        InvalidationObjectChangeRecord(
                            change_id=f"ICHANGE_{stable_hash({'run': propagation.propagation_run_id, 'object': change.object_id, 'status': change.new_status, 'reason': change.reason_code})[:24].upper()}",
                            propagation_run_id=propagation.propagation_run_id,
                            object_id=change.object_id,
                            object_type=change.object_type,
                            previous_status=change.previous_status,
                            new_status=change.new_status,
                            reason_code=change.reason_code,
                            parent_cause_ids=change.parent_cause_ids,
                            payload=change.to_dict(),
                            created_at=now,
                            schema_version=OBJECT_CHANGE_SCHEMA_VERSION,
                        )
                    )
                self._checkpoint("changes")
                certificate_repository = AssuranceCertificateRepository(self.connection)
                revocation_repository = CertificateRevocationRepository(self.connection)
                revocation_service = CertificateRevocationService()
                original_by_id = {item.certificate_id: item for item in certificates}
                for certificate_id in propagation.revoked_certificate_ids:
                    original = certificate_repository.get(certificate_id)
                    if original is None:
                        raise InvalidationPersistenceError(
                            f"certificate missing for revocation: {certificate_id}"
                        )
                    revoked = revocation_service.revoke(
                        certificate=original,
                        event_id=event.event_id,
                        reason_codes=propagation.reason_codes
                        or ("CRITICAL_DEPENDENCY_INVALIDATED",),
                        revoked_at=now,
                        propagation_run_id=propagation.propagation_run_id,
                    )
                    stored = certificate_repository.revoke(
                        certificate_id,
                        revoked_at=now,
                        reason=revoked.revocation_reason or "invalidation",
                    )
                    revoked_records.append(stored)
                    previous = original_by_id.get(certificate_id, original)
                    revocation_repository.create(
                        CertificateRevocationRecord(
                            revocation_id=f"CREVOKE_{stable_hash({'run': propagation.propagation_run_id, 'certificate': certificate_id})[:24].upper()}",
                            propagation_run_id=propagation.propagation_run_id,
                            certificate_id=certificate_id,
                            event_id=event.event_id,
                            reason_codes=propagation.reason_codes
                            or ("CRITICAL_DEPENDENCY_INVALIDATED",),
                            revoked_at=now,
                            previous_release_eligibility=previous.release_eligibility,
                            schema_version=REVOCATION_RECORD_SCHEMA_VERSION,
                        )
                    )
                self._checkpoint("revocations")
                event_repository = AssuranceEventRepository(self.connection)
                for lifecycle_event in events:
                    event_repository.create(lifecycle_event)
                self._checkpoint("events")
        except InvalidationPersistenceError:
            raise
        except Exception as exc:
            raise InvalidationPersistenceError(
                f"invalidation transaction failed: {type(exc).__name__}"
            ) from exc
        stored_record = run_repository.get(record.propagation_run_id)
        if stored_record is None:
            raise InvalidationPersistenceError(
                "persisted invalidation run is missing after commit"
            )
        return InvalidationPersistenceResult(
            propagation=propagation,
            run_record=stored_record,
            graph_after=propagation.graph_after,
            revoked_certificates=tuple(revoked_records),
            assurance_events=events,
            already_exists=False,
            dry_run=False,
        )


__all__ = [
    "InvalidationPersistenceError",
    "InvalidationPersistenceResult",
    "InvalidationService",
]
