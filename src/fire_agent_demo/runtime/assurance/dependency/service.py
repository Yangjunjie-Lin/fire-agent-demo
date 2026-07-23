"""Transactional offline compiler/ACTAH/certificate persistence closure."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping

from ..adapters.certificate_adapter import compile_initial_assurance_certificates
from ..adapters.plan_adapter import deterministic_id
from ..adapters.service import (
    InitialAssuranceCompilationResult,
    InitialAssuranceCompilationService,
)
from ..contracts import (
    ASSURANCE_EVENT_SCHEMA_VERSION,
    AssuranceCertificate,
    AssuranceEvent,
    CertificateDependency,
)
from ..contracts.common import stable_hash, utc_iso
from ..graph import ACTAHBuilder, ACTAHGraph
from ..storage import (
    ACTAHGraphSnapshotRepository,
    AssuranceCertificateRepository,
    AssuranceEventRepository,
    CertificateDependencyRepository,
    DependencyCandidateRepository,
    DependencyCompilationRepository,
    PlanDependencyRepository,
    PlanVersionRepository,
    StateSnapshotRepository,
    assurance_transaction,
)
from .compiler import DependencyCompilationResult, DependencyCompiler
from .config import DependencyCompilerConfig
from .contracts import (
    COMPILATION_RECORD_SCHEMA_VERSION,
    DependencyCompilationRecord,
)
from .errors import DependencyPersistenceError
from .source_bundle import build_dependency_source_bundle


@dataclass(frozen=True, slots=True)
class DependencyCompilationClosureResult:
    initial_bundle: InitialAssuranceCompilationResult
    compilation: DependencyCompilationResult
    certificates: tuple[AssuranceCertificate, ...]
    certificate_dependencies: tuple[CertificateDependency, ...]
    actah_graph: ACTAHGraph
    compilation_record: DependencyCompilationRecord
    assurance_events: tuple[AssuranceEvent, ...]
    already_exists: bool
    dry_run: bool


class DependencyCompilationService:
    """Compile and persist locally without re-running runtime authorities."""

    def __init__(
        self,
        connection,
        *,
        clock: Callable[[], Any],
        failure_hook: Callable[[str], None] | None = None,
    ) -> None:
        self.connection = connection
        self.clock = clock
        self.failure_hook = failure_hook

    def _checkpoint(self, name: str) -> None:
        if self.failure_hook:
            self.failure_hook(name)

    def _event(
        self,
        *,
        base: InitialAssuranceCompilationResult,
        event_type: str,
        payload: dict[str, Any],
        now: str,
        certificate_id: str | None = None,
        dependency_id: str | None = None,
    ) -> AssuranceEvent:
        identity = {
            "plan_version_id": base.plan_version.plan_version_id,
            "event_type": event_type,
            "certificate_id": certificate_id,
            "dependency_id": dependency_id,
            "payload": payload,
        }
        return AssuranceEvent(
            assurance_event_id=deterministic_id("AEVENT", identity),
            scene_id=base.plan_version.scene_id,
            incident_id=base.plan_version.incident_id,
            plan_id=base.plan_version.plan_id,
            plan_version_id=base.plan_version.plan_version_id,
            certificate_id=certificate_id,
            dependency_id=dependency_id,
            event_type=event_type,
            event_payload=payload,
            triggered_by="canonical_dependency_compilation_service",
            occurred_at=now,
            schema_version=ASSURANCE_EVENT_SCHEMA_VERSION,
            created_at=now,
            updated_at=now,
            source="canonical_dependency_compilation_service",
            provenance={
                "trace_id": base.normalized_result.trace_id,
                "run_id": base.normalized_result.run_id,
            },
            metadata={},
        )

    def _events(
        self,
        *,
        base: InitialAssuranceCompilationResult,
        compilation: DependencyCompilationResult,
        certificates: tuple[AssuranceCertificate, ...],
        links: tuple[CertificateDependency, ...],
        graph: ACTAHGraph,
        now: str,
    ) -> tuple[AssuranceEvent, ...]:
        events = [
            self._event(
                base=base,
                event_type="DEPENDENCY_COMPILATION_STARTED",
                payload={
                    "compiler_version": compilation.compiler_version,
                    "source_bundle_hash": compilation.source_bundle.bundle_hash(),
                },
                now=now,
            )
        ]
        events.extend(
            self._event(
                base=base,
                event_type="DEPENDENCY_RECORDED",
                payload={
                    "dependency_id": item.dependency_id,
                    "dependency_type": item.dependency_type,
                    "current_status": item.current_status,
                },
                now=now,
                dependency_id=item.dependency_id,
            )
            for item in compilation.compiled_dependencies
        )
        events.append(
            self._event(
                base=base,
                event_type="DEPENDENCY_COMPILATION_COMPLETED",
                payload={
                    "compilation_hash": compilation.compilation_hash,
                    "completeness": compilation.completeness_report.to_dict(),
                    "actah_graph_id": graph.graph_id,
                    "actah_fingerprint": graph.fingerprint(),
                },
                now=now,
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
                    base=base,
                    event_type=event_type,
                    payload={
                        "certificate_id": certificate.certificate_id,
                        "dependency_hash": certificate.dependency_hash,
                        "release_eligibility": certificate.release_eligibility,
                    },
                    now=now,
                    certificate_id=certificate.certificate_id,
                )
            )
        events.extend(
            self._event(
                base=base,
                event_type="CERTIFICATE_DEPENDENCY_LINKED",
                payload={
                    "certificate_dependency_id": link.certificate_dependency_id,
                    "dependency_hash": link.dependency_hash,
                },
                now=now,
                certificate_id=link.certificate_id,
                dependency_id=link.dependency_id,
            )
            for link in links
        )
        return tuple(events)

    def compile_and_persist(
        self,
        runtime_result: Mapping[str, Any],
        *,
        state_input: Mapping[str, Any] | None = None,
        config: DependencyCompilerConfig | None = None,
        dry_run: bool = False,
    ) -> DependencyCompilationClosureResult:
        now = utc_iso(self.clock())
        initial_service = InitialAssuranceCompilationService(
            self.connection, clock=lambda: now
        )
        base = initial_service.compile_and_persist(
            runtime_result,
            state_input=state_input,
            dry_run=True,
            ignore_existing=True,
        )
        source_bundle = build_dependency_source_bundle(
            base.normalized_result,
            state_snapshot=base.state_snapshot,
            runtime_result=runtime_result,
            explicit_dependencies=base.plan_dependencies,
        )
        compiler_config = config or DependencyCompilerConfig()
        compilation = DependencyCompiler(clock=lambda: now).compile(
            plan_version=base.plan_version,
            normalized_runtime_result=base.normalized_result,
            state_snapshot=base.state_snapshot,
            certificates=base.assurance_certificates,
            source_bundle=source_bundle,
            config=compiler_config,
        )
        certificates, links = compile_initial_assurance_certificates(
            base.normalized_result,
            base.plan_version,
            compilation.compiled_dependencies,
            compilation.legacy_compilation_report,
            clock=lambda: now,
        )
        graph = ACTAHBuilder(clock=lambda: now).build(
            plan_version=base.plan_version,
            plan_dependencies=compilation.compiled_dependencies,
            certificates=certificates,
            certificate_dependencies=links,
            state_snapshot=base.state_snapshot,
            dependency_compilation_status=compilation.status,
            missing_dependency_categories=compilation.completeness_report.missing_dependency_categories,
            catalog_action_ids=[
                str(item["action_id"]) for item in base.normalized_result.action_catalog
            ],
        )
        validation = graph.validate(at_time=now)
        if validation.errors:
            raise DependencyPersistenceError(
                "ACTAH validation failed: " + ",".join(validation.error_codes)
            )
        compilation_id = f"DCOMP_{stable_hash({'plan_version_id': base.plan_version.plan_version_id, 'compiler_version': compiler_config.compiler_version, 'config_hash': compiler_config.config_hash(), 'source_bundle_hash': source_bundle.bundle_hash()})[:24].upper()}"
        record = DependencyCompilationRecord(
            compilation_id=compilation_id,
            plan_version_id=base.plan_version.plan_version_id,
            snapshot_id=base.plan_version.based_on_snapshot_id,
            compiler_name=compiler_config.compiler_name,
            compiler_version=compiler_config.compiler_version,
            config_hash=compiler_config.config_hash(),
            source_bundle_hash=source_bundle.bundle_hash(),
            compilation_hash=compilation.compilation_hash,
            completeness_status=compilation.status,
            completeness_report=compilation.completeness_report.to_dict(),
            audit_manifest=compilation.audit_manifest.to_dict(),
            created_at=now,
            schema_version=COMPILATION_RECORD_SCHEMA_VERSION,
        )
        events = self._events(
            base=base,
            compilation=compilation,
            certificates=tuple(certificates),
            links=tuple(links),
            graph=graph,
            now=now,
        )
        existing = DependencyCompilationRepository(
            self.connection
        ).get_by_compilation_hash(compilation.compilation_hash)
        if existing is not None:
            stored_candidates = DependencyCandidateRepository(
                self.connection
            ).list_by_compilation(existing.compilation_id)
            if len(stored_candidates) != len(compilation.candidates):
                raise DependencyPersistenceError(
                    "existing compilation candidate count mismatch"
                )
            stored_graph = ACTAHGraphSnapshotRepository(
                self.connection
            ).get_by_fingerprint(graph.fingerprint())
            if stored_graph is None:
                raise DependencyPersistenceError(
                    "existing compilation is missing ACTAH snapshot"
                )
            return DependencyCompilationClosureResult(
                initial_bundle=base,
                compilation=compilation,
                certificates=tuple(certificates),
                certificate_dependencies=tuple(links),
                actah_graph=stored_graph,
                compilation_record=existing,
                assurance_events=events,
                already_exists=True,
                dry_run=dry_run,
            )
        result = DependencyCompilationClosureResult(
            initial_bundle=base,
            compilation=compilation,
            certificates=tuple(certificates),
            certificate_dependencies=tuple(links),
            actah_graph=graph,
            compilation_record=record,
            assurance_events=events,
            already_exists=False,
            dry_run=dry_run,
        )
        if dry_run:
            return result
        try:
            with assurance_transaction(self.connection):
                snapshot_repository = StateSnapshotRepository(self.connection)
                if base.state_snapshot is not None:
                    stored = snapshot_repository.get(base.state_snapshot.snapshot_id)
                    if stored is None:
                        snapshot_repository.create(base.state_snapshot)
                    elif stored.snapshot_hash != base.state_snapshot.snapshot_hash:
                        raise DependencyPersistenceError("snapshot identity collision")
                plan_repository = PlanVersionRepository(self.connection)
                stored_plan = plan_repository.get(base.plan_version.plan_version_id)
                if stored_plan is None:
                    plan_repository.create(base.plan_version)
                elif stored_plan.plan_hash != base.plan_version.plan_hash:
                    raise DependencyPersistenceError("plan identity collision")
                self._checkpoint("plan")
                dependency_repository = PlanDependencyRepository(self.connection)
                for dependency in compilation.compiled_dependencies:
                    stored_dependency = dependency_repository.get(
                        dependency.dependency_id
                    )
                    if stored_dependency is None:
                        dependency_repository.create(dependency)
                    elif stored_dependency.to_dict() != dependency.to_dict():
                        raise DependencyPersistenceError(
                            "dependency identity collision"
                        )
                self._checkpoint("dependencies")
                certificate_repository = AssuranceCertificateRepository(self.connection)
                for certificate in certificates:
                    stored_certificate = certificate_repository.get(
                        certificate.certificate_id
                    )
                    if stored_certificate is None:
                        certificate_repository.create(certificate)
                    elif stored_certificate.to_dict() != certificate.to_dict():
                        raise DependencyPersistenceError(
                            "certificate identity collision"
                        )
                link_repository = CertificateDependencyRepository(self.connection)
                for link in links:
                    stored_link = link_repository.get(link.certificate_dependency_id)
                    if stored_link is None:
                        link_repository.create(link)
                    elif stored_link.to_dict() != link.to_dict():
                        raise DependencyPersistenceError(
                            "certificate link identity collision"
                        )
                self._checkpoint("certificates")
                event_repository = AssuranceEventRepository(self.connection)
                for event in events:
                    if event_repository.get(event.assurance_event_id) is None:
                        event_repository.create(event)
                graph_repository = ACTAHGraphSnapshotRepository(self.connection)
                if graph_repository.get_by_fingerprint(graph.fingerprint()) is None:
                    graph_repository.create(graph)
                self._checkpoint("graph")
                DependencyCompilationRepository(self.connection).create(record)
                candidate_repository = DependencyCandidateRepository(self.connection)
                for candidate in compilation.candidates:
                    candidate_repository.create(record.compilation_id, candidate)
                self._checkpoint("audit")
        except DependencyPersistenceError:
            raise
        except Exception as exc:
            raise DependencyPersistenceError(
                f"dependency compilation transaction failed: {type(exc).__name__}"
            ) from exc
        return result


__all__ = [
    "DependencyCompilationClosureResult",
    "DependencyCompilationService",
]
