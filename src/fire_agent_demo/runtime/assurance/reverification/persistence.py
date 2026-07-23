"""Atomic append-only Prompt 9 persistence transaction."""

from __future__ import annotations

from typing import Any, Callable, Sequence

from ..adapters.plan_adapter import deterministic_id
from ..contracts import ASSURANCE_EVENT_SCHEMA_VERSION, AssuranceEvent
from ..graph import ACTAHGraph
from ..storage import (
    ACTAHGraphSnapshotRepository,
    AssuranceCertificateRepository,
    AssuranceEventRepository,
    CertificateDependencyRepository,
    PlanVersionRepository,
    ReverificationRunRepository,
    VerificationCacheRepository,
    assurance_transaction,
)
from .contracts import (
    AssuranceSemanticDiff,
    CertificateReuseDecision,
    EquivalenceResult,
    FullVerificationResult,
    ReverificationRunRecord,
    ReverificationScope,
)
from .executor import SelectiveExecution


class ReverificationPersistenceError(RuntimeError):
    pass


class ReverificationPersistenceService:
    def __init__(
        self,
        connection,
        *,
        failure_hook: Callable[[str], None] | None = None,
    ) -> None:
        self.connection = connection
        self.failure_hook = failure_hook

    def _checkpoint(self, name: str) -> None:
        if self.failure_hook:
            self.failure_hook(name)

    def _event(
        self,
        *,
        plan_version_id: str,
        run_id: str,
        event_type: str,
        payload: dict[str, Any],
        occurred_at: str,
        certificate_id: str | None = None,
    ) -> AssuranceEvent:
        identity = {
            "run_id": run_id,
            "event_type": event_type,
            "certificate_id": certificate_id,
            "payload": payload,
        }
        return AssuranceEvent(
            assurance_event_id=deterministic_id("AEVENT", identity),
            scene_id=None,
            incident_id=None,
            plan_id=None,
            plan_version_id=plan_version_id,
            certificate_id=certificate_id,
            dependency_id=None,
            event_type=event_type,
            event_payload=payload,
            triggered_by="selective_reverification_service",
            occurred_at=occurred_at,
            schema_version=ASSURANCE_EVENT_SCHEMA_VERSION,
            created_at=occurred_at,
            updated_at=occurred_at,
            source="selective_reverification_service",
            provenance={"reverification_run_id": run_id},
            metadata={},
        )

    def persist(
        self,
        *,
        record: ReverificationRunRecord,
        semantic_diff: AssuranceSemanticDiff,
        scope: ReverificationScope,
        reuse_decisions: Sequence[CertificateReuseDecision],
        execution: SelectiveExecution,
        full_result: FullVerificationResult,
        equivalence: EquivalenceResult,
        derived_certificates: Sequence[Any] = (),
        certificate_dependencies: Sequence[Any] = (),
        cache_entries: Sequence[Any] = (),
        derived_graph: ACTAHGraph | None = None,
    ) -> bool:
        existing = ReverificationRunRepository(self.connection).get(record.run_id)
        if existing is not None:
            return True
        if (
            PlanVersionRepository(self.connection).get(record.old_plan_version_id)
            is None
            or PlanVersionRepository(self.connection).get(record.new_plan_version_id)
            is None
        ):
            raise ReverificationPersistenceError(
                "old and new PlanVersion records must pre-exist selective re-verification"
            )
        try:
            with assurance_transaction(self.connection):
                ReverificationRunRepository(self.connection).create(
                    record=record,
                    diff=semantic_diff,
                    scope=scope,
                    reuse_decisions=tuple(reuse_decisions),
                    cache_decisions=execution.cache_lookups,
                    incremental_result=execution.result,
                    full_result=full_result,
                    equivalence=equivalence,
                )
                self._checkpoint("run")
                certificates = AssuranceCertificateRepository(self.connection)
                links = CertificateDependencyRepository(self.connection)
                for certificate in derived_certificates:
                    existing_certificate = certificates.get(certificate.certificate_id)
                    if existing_certificate is None:
                        certificates.create(certificate)
                    elif existing_certificate.to_dict() != certificate.to_dict():
                        raise ReverificationPersistenceError(
                            "derived certificate identity collision"
                        )
                for link in certificate_dependencies:
                    try:
                        links.create(link)
                    except Exception:
                        existing_link = links.get(link.certificate_dependency_id)
                        if (
                            existing_link is None
                            or existing_link.to_dict() != link.to_dict()
                        ):
                            raise
                self._checkpoint("certificates")
                cache_repository = VerificationCacheRepository(self.connection)
                for cache_entry in cache_entries:
                    try:
                        if (
                            cache_repository.get_by_semantic_key(
                                cache_entry.semantic_cache_key
                            )
                            is None
                        ):
                            cache_repository.create(cache_entry)
                    except Exception:
                        # Cache persistence is an optimization and cannot change verdicts.
                        continue
                self._checkpoint("cache")
                if derived_graph is not None:
                    if (
                        ACTAHGraphSnapshotRepository(self.connection).get(
                            derived_graph.graph_id
                        )
                        is None
                    ):
                        ACTAHGraphSnapshotRepository(self.connection).create(
                            derived_graph
                        )
                self._checkpoint("graph")
                events = [
                    self._event(
                        plan_version_id=record.new_plan_version_id,
                        run_id=record.run_id,
                        event_type="SEMANTIC_DIFF_COMPLETED",
                        payload={
                            "semantic_diff_hash": semantic_diff.semantic_diff_hash
                        },
                        occurred_at=record.created_at,
                    ),
                    self._event(
                        plan_version_id=record.new_plan_version_id,
                        run_id=record.run_id,
                        event_type="REVERIFICATION_SCOPE_COMPUTED",
                        payload={"scope_hash": scope.scope_hash},
                        occurred_at=record.created_at,
                    ),
                    self._event(
                        plan_version_id=record.new_plan_version_id,
                        run_id=record.run_id,
                        event_type="SELECTIVE_REVERIFICATION_STARTED",
                        payload={"run_id": record.run_id},
                        occurred_at=record.created_at,
                    ),
                    self._event(
                        plan_version_id=record.new_plan_version_id,
                        run_id=record.run_id,
                        event_type="INCREMENTAL_FULL_EQUIVALENCE_CHECKED",
                        payload=equivalence.to_dict(),
                        occurred_at=record.created_at,
                    ),
                ]
                events.extend(
                    self._event(
                        plan_version_id=record.new_plan_version_id,
                        run_id=record.run_id,
                        event_type=(
                            "CERTIFICATE_REUSE_ALLOWED"
                            if decision.decision.value == "REUSE_ALLOWED"
                            else "CERTIFICATE_REUSE_REJECTED"
                        ),
                        payload=decision.to_dict(),
                        occurred_at=record.created_at,
                        certificate_id=decision.source_certificate_id,
                    )
                    for decision in reuse_decisions
                )
                events.extend(
                    self._event(
                        plan_version_id=record.new_plan_version_id,
                        run_id=record.run_id,
                        event_type=(
                            "VERIFICATION_CACHE_HIT"
                            if lookup.accepted_cache_hit
                            else "VERIFICATION_CACHE_REJECTED"
                            if lookup.rejected_cache_hit
                            else "VERIFICATION_CACHE_MISS"
                        ),
                        payload=lookup.to_dict(),
                        occurred_at=record.created_at,
                    )
                    for lookup in execution.cache_lookups
                )
                if execution.result.full_fallback_used:
                    events.append(
                        self._event(
                            plan_version_id=record.new_plan_version_id,
                            run_id=record.run_id,
                            event_type="FULL_REVERIFICATION_FALLBACK",
                            payload={"reason_codes": list(scope.reason_codes)},
                            occurred_at=record.created_at,
                        )
                    )
                events.extend(
                    self._event(
                        plan_version_id=record.new_plan_version_id,
                        run_id=record.run_id,
                        event_type="DERIVED_CERTIFICATE_ISSUED",
                        payload={
                            "certificate_id": certificate.certificate_id,
                            "certificate_hash": certificate.certificate_hash,
                        },
                        occurred_at=record.created_at,
                        certificate_id=certificate.certificate_id,
                    )
                    for certificate in derived_certificates
                )
                events.append(
                    self._event(
                        plan_version_id=record.new_plan_version_id,
                        run_id=record.run_id,
                        event_type=(
                            "SELECTIVE_REVERIFICATION_COMPLETED"
                            if equivalence.equivalent
                            else "INCREMENTAL_FULL_MISMATCH_DETECTED"
                        ),
                        payload={
                            "equivalence_hash": equivalence.equivalence_hash,
                            "unsafe_incremental_acceptance": equivalence.unsafe_incremental_acceptance,
                        },
                        occurred_at=record.created_at,
                    )
                )
                event_repository = AssuranceEventRepository(self.connection)
                for event in events:
                    event_repository.create(event)
                self._checkpoint("events")
        except ReverificationPersistenceError:
            raise
        except Exception as exc:
            raise ReverificationPersistenceError(
                f"reverification transaction failed: {type(exc).__name__}"
            ) from exc
        return False


__all__ = [
    "ReverificationPersistenceError",
    "ReverificationPersistenceService",
]
