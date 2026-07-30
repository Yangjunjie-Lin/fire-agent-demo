"""Transactional offline orchestration for the initial assurance bundle."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Callable, Mapping

from ..contracts import (
    ASSURANCE_EVENT_SCHEMA_VERSION,
    AssuranceCertificate,
    AssuranceEvent,
    CertificateDependency,
    DependencyCompilationReport,
    NormalizedAssuranceRuntimeResult,
    PlanDependency,
    PlanVersion,
    StateSnapshot,
    utc_iso,
)
from ..storage import (
    AssuranceCertificateRepository,
    AssuranceEventRepository,
    CertificateDependencyRepository,
    PlanDependencyRepository,
    PlanVersionRepository,
    StateSnapshotRepository,
    assurance_transaction,
)
from .certificate_adapter import compile_initial_assurance_certificates
from .dependency_adapter import compile_explicit_plan_dependencies
from .errors import CompilationPersistenceError
from .existing_results import build_state_snapshot_from_current_state
from .plan_adapter import IdGenerator, compile_plan_version, deterministic_id
from .runtime_input import normalize_runtime_result


@dataclass(frozen=True, slots=True)
class InitialAssuranceCompilationResult:
    state_snapshot: StateSnapshot | None
    normalized_result: NormalizedAssuranceRuntimeResult
    plan_version: PlanVersion
    plan_dependencies: tuple[PlanDependency, ...]
    dependency_compilation_report: DependencyCompilationReport
    assurance_certificates: tuple[AssuranceCertificate, ...]
    certificate_dependencies: tuple[CertificateDependency, ...]
    assurance_events: tuple[AssuranceEvent, ...]
    compilation_status: str
    warnings: tuple[str, ...]
    errors: tuple[str, ...]
    already_exists: bool
    dry_run: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "state_snapshot": self.state_snapshot.to_dict()
            if self.state_snapshot
            else None,
            "normalized_result": self.normalized_result.to_dict(),
            "plan_version": self.plan_version.to_dict(),
            "plan_dependencies": [item.to_dict() for item in self.plan_dependencies],
            "dependency_compilation_report": self.dependency_compilation_report.to_dict(),
            "assurance_certificates": [
                item.to_dict() for item in self.assurance_certificates
            ],
            "certificate_dependencies": [
                item.to_dict() for item in self.certificate_dependencies
            ],
            "assurance_events": [item.to_dict() for item in self.assurance_events],
            "compilation_status": self.compilation_status,
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "already_exists": self.already_exists,
            "dry_run": self.dry_run,
        }


class InitialAssuranceCompilationService:
    """Compile existing outputs; never re-run ESCP, Safety, HITL or Final Gate."""

    def __init__(
        self,
        connection,
        *,
        clock: Callable[[], Any],
        id_generator: IdGenerator | None = None,
    ) -> None:
        self.connection = connection
        self.clock = clock
        self.id_generator = id_generator or deterministic_id

    def _snapshot(
        self,
        normalized: NormalizedAssuranceRuntimeResult,
        state_input: Mapping[str, Any] | None,
        now: str,
    ) -> StateSnapshot | None:
        source = (
            state_input
            if isinstance(state_input, Mapping)
            else normalized.state_snapshot
        )
        if not isinstance(source, Mapping):
            return None
        current_state = (
            source.get("current_state")
            if isinstance(source.get("current_state"), Mapping)
            else source
        )
        version = int(source.get("snapshot_version") or 1)
        captured_at = source.get("captured_at") or source.get("observed_at") or now
        snapshot_id = self.id_generator(
            "SNP",
            {
                "scene_id": normalized.scene_id,
                "incident_id": normalized.incident_id,
                "snapshot_version": version,
                "current_state": current_state,
            },
        )
        return build_state_snapshot_from_current_state(
            current_state,
            scene_id=normalized.scene_id,
            incident_id=normalized.incident_id,
            snapshot_version=version,
            captured_at=captured_at,
            source_event_ids=source.get("source_event_ids", []),
            source_versions=source.get("source_versions", {}),
            completeness_status=str(source.get("completeness_status") or "COMPLETE"),
            confidence_summary=source.get("confidence_summary", {}),
            conflict_summary=source.get("conflict_summary", {}),
            freshness_summary=source.get("freshness_summary", {}),
            snapshot_id=snapshot_id,
            source="initial_assurance_compilation_service",
            provenance={"trace_id": normalized.trace_id, "run_id": normalized.run_id},
        )

    def _event(
        self,
        *,
        normalized: NormalizedAssuranceRuntimeResult,
        plan: PlanVersion,
        event_type: str,
        payload: dict[str, Any],
        occurred_at: str,
        certificate_id: str | None = None,
        dependency_id: str | None = None,
    ) -> AssuranceEvent:
        identity = {
            "plan_version_id": plan.plan_version_id,
            "event_type": event_type,
            "certificate_id": certificate_id,
            "dependency_id": dependency_id,
            "payload": payload,
        }
        return AssuranceEvent(
            assurance_event_id=self.id_generator("AEVENT", identity),
            scene_id=normalized.scene_id,
            incident_id=normalized.incident_id,
            plan_id=plan.plan_id,
            plan_version_id=plan.plan_version_id,
            certificate_id=certificate_id,
            dependency_id=dependency_id,
            event_type=event_type,
            event_payload=payload,
            triggered_by="initial_assurance_compilation_service",
            occurred_at=occurred_at,
            schema_version=ASSURANCE_EVENT_SCHEMA_VERSION,
            created_at=occurred_at,
            updated_at=occurred_at,
            source="initial_assurance_compilation_service",
            provenance={"trace_id": normalized.trace_id, "run_id": normalized.run_id},
            metadata={},
        )

    def _events(
        self,
        *,
        normalized: NormalizedAssuranceRuntimeResult,
        snapshot: StateSnapshot | None,
        plan: PlanVersion,
        dependencies: list[PlanDependency],
        report: DependencyCompilationReport,
        certificates: list[AssuranceCertificate],
        links: list[CertificateDependency],
        occurred_at: str,
    ) -> list[AssuranceEvent]:
        events: list[AssuranceEvent] = []
        if snapshot:
            events.append(
                self._event(
                    normalized=normalized,
                    plan=plan,
                    event_type="STATE_SNAPSHOT_LINKED",
                    payload={
                        "snapshot_id": snapshot.snapshot_id,
                        "snapshot_hash": snapshot.snapshot_hash,
                    },
                    occurred_at=occurred_at,
                )
            )
        events.append(
            self._event(
                normalized=normalized,
                plan=plan,
                event_type="PLAN_VERSION_COMPILED",
                payload={
                    "plan_version_id": plan.plan_version_id,
                    "plan_hash": plan.plan_hash,
                },
                occurred_at=occurred_at,
            )
        )
        events.append(
            self._event(
                normalized=normalized,
                plan=plan,
                event_type="DEPENDENCY_COMPILATION_STARTED",
                payload={
                    "expected_dependency_categories": report.expected_dependency_categories
                },
                occurred_at=occurred_at,
            )
        )
        for dependency in dependencies:
            events.append(
                self._event(
                    normalized=normalized,
                    plan=plan,
                    event_type="DEPENDENCY_RECORDED",
                    payload={
                        "dependency_id": dependency.dependency_id,
                        "dependency_type": dependency.dependency_type,
                        "current_status": dependency.current_status,
                    },
                    occurred_at=occurred_at,
                    dependency_id=dependency.dependency_id,
                )
            )
        events.append(
            self._event(
                normalized=normalized,
                plan=plan,
                event_type="DEPENDENCY_COMPILATION_COMPLETED",
                payload=report.to_dict(),
                occurred_at=occurred_at,
            )
        )
        events.append(
            self._event(
                normalized=normalized,
                plan=plan,
                event_type="CERTIFICATE_COMPILATION_STARTED",
                payload={"certificate_count": len(certificates)},
                occurred_at=occurred_at,
            )
        )
        for certificate in certificates:
            event_type = (
                "CERTIFICATE_ISSUED"
                if certificate.verification_status == "VERIFIED"
                else "CERTIFICATE_INCOMPLETE"
                if certificate.verification_status == "INCOMPLETE"
                else "CERTIFICATE_REJECTED"
            )
            events.append(
                self._event(
                    normalized=normalized,
                    plan=plan,
                    event_type=event_type,
                    payload={
                        "certificate_id": certificate.certificate_id,
                        "certificate_type": certificate.certificate_type,
                        "verification_status": certificate.verification_status,
                        "release_eligibility": certificate.release_eligibility,
                    },
                    occurred_at=occurred_at,
                    certificate_id=certificate.certificate_id,
                )
            )
        for link in links:
            events.append(
                self._event(
                    normalized=normalized,
                    plan=plan,
                    event_type="CERTIFICATE_DEPENDENCY_LINKED",
                    payload={
                        "certificate_dependency_id": link.certificate_dependency_id,
                        "dependency_hash": link.dependency_hash,
                    },
                    occurred_at=occurred_at,
                    certificate_id=link.certificate_id,
                    dependency_id=link.dependency_id,
                )
            )
        return events

    def _existing_result(
        self,
        *,
        normalized: NormalizedAssuranceRuntimeResult,
        snapshot: StateSnapshot | None,
        plan: PlanVersion,
        report: DependencyCompilationReport,
        dry_run: bool,
    ) -> InitialAssuranceCompilationResult | None:
        plan_repository = PlanVersionRepository(self.connection)
        existing_plan = plan_repository.get(plan.plan_version_id)
        if existing_plan is None:
            return None
        if existing_plan.plan_hash != plan.plan_hash:
            raise CompilationPersistenceError(
                "stable plan_version_id collision with different plan_hash"
            )
        dependencies = PlanDependencyRepository(self.connection).list_by_plan_version(
            plan.plan_version_id
        )
        certificates = AssuranceCertificateRepository(
            self.connection
        ).list_by_plan_version(plan.plan_version_id)
        link_repository = CertificateDependencyRepository(self.connection)
        links = [
            link
            for certificate in certificates
            for link in link_repository.list_by_certificate(certificate.certificate_id)
        ]
        events = AssuranceEventRepository(self.connection).list_by_plan_version(
            plan.plan_version_id
        )
        stored_snapshot = (
            StateSnapshotRepository(self.connection).get(
                existing_plan.based_on_snapshot_id
            )
            if existing_plan.based_on_snapshot_id
            else snapshot
        )
        plan_certificate = next(
            (item for item in certificates if item.certificate_type == "PLAN"), None
        )
        return InitialAssuranceCompilationResult(
            state_snapshot=stored_snapshot,
            normalized_result=normalized,
            plan_version=existing_plan,
            plan_dependencies=tuple(dependencies),
            dependency_compilation_report=report,
            assurance_certificates=tuple(certificates),
            certificate_dependencies=tuple(links),
            assurance_events=tuple(events),
            compilation_status=plan_certificate.verification_status
            if plan_certificate
            else report.status,
            warnings=tuple(report.warnings),
            errors=tuple(report.errors),
            already_exists=True,
            dry_run=dry_run,
        )

    def compile_and_persist(
        self,
        runtime_result: Mapping[str, Any],
        *,
        state_input: Mapping[str, Any] | None = None,
        parent_plan_version_id: str | None = None,
        planning_mode: str = "INITIAL",
        version_number: int = 1,
        dry_run: bool = False,
        ignore_existing: bool = False,
    ) -> InitialAssuranceCompilationResult:
        now = utc_iso(self.clock())
        normalized = normalize_runtime_result(
            runtime_result,
            state_input=state_input,
            clock=lambda: now,
        )
        snapshot = self._snapshot(normalized, state_input, now)
        if snapshot is not None:
            normalized = replace(normalized, state_snapshot=snapshot.to_dict())
        plan = compile_plan_version(
            normalized,
            parent_plan_version_id=parent_plan_version_id,
            planning_mode=planning_mode,
            version_number=version_number,
            clock=lambda: now,
            id_generator=self.id_generator,
        )
        dependencies, report = compile_explicit_plan_dependencies(
            normalized,
            plan,
            clock=lambda: now,
            id_generator=self.id_generator,
        )
        existing = (
            None
            if ignore_existing
            else self._existing_result(
                normalized=normalized,
                snapshot=snapshot,
                plan=plan,
                report=report,
                dry_run=dry_run,
            )
        )
        if existing is not None:
            return existing
        certificates, links = compile_initial_assurance_certificates(
            normalized,
            plan,
            dependencies,
            report,
            clock=lambda: now,
            id_generator=self.id_generator,
        )
        events = self._events(
            normalized=normalized,
            snapshot=snapshot,
            plan=plan,
            dependencies=dependencies,
            report=report,
            certificates=certificates,
            links=links,
            occurred_at=now,
        )
        plan_certificate = next(
            item for item in certificates if item.certificate_type == "PLAN"
        )
        result = InitialAssuranceCompilationResult(
            state_snapshot=snapshot,
            normalized_result=normalized,
            plan_version=plan,
            plan_dependencies=tuple(dependencies),
            dependency_compilation_report=report,
            assurance_certificates=tuple(certificates),
            certificate_dependencies=tuple(links),
            assurance_events=tuple(events),
            compilation_status=plan_certificate.verification_status,
            warnings=tuple(report.warnings),
            errors=tuple(report.errors),
            already_exists=False,
            dry_run=dry_run,
        )
        if dry_run:
            return result
        try:
            with assurance_transaction(self.connection):
                snapshot_repository = StateSnapshotRepository(self.connection)
                if snapshot is not None:
                    existing_snapshot = snapshot_repository.get(snapshot.snapshot_id)
                    if existing_snapshot is None:
                        snapshot_repository.create(snapshot)
                    elif existing_snapshot.snapshot_hash != snapshot.snapshot_hash:
                        raise CompilationPersistenceError(
                            "snapshot ID collision with different hash"
                        )
                PlanVersionRepository(self.connection).create(plan)
                dependency_repository = PlanDependencyRepository(self.connection)
                for dependency in dependencies:
                    dependency_repository.create(dependency)
                certificate_repository = AssuranceCertificateRepository(self.connection)
                for certificate in certificates:
                    certificate_repository.create(certificate)
                link_repository = CertificateDependencyRepository(self.connection)
                for link in links:
                    link_repository.create(link)
                event_repository = AssuranceEventRepository(self.connection)
                for event in events:
                    event_repository.create(event)
        except CompilationPersistenceError:
            raise
        except Exception as exc:
            raise CompilationPersistenceError(
                f"initial assurance transaction failed: {type(exc).__name__}"
            ) from exc
        return result


__all__ = [
    "InitialAssuranceCompilationResult",
    "InitialAssuranceCompilationService",
]
