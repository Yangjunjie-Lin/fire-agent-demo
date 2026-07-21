"""Canonical offline Prompt 9 selective re-verification service."""

from __future__ import annotations

from dataclasses import dataclass, replace
from time import perf_counter
from typing import Any, Callable

from ..contracts.common import stable_hash, utc_iso
from ..graph import ACTAHGraph
from ..graph.adapters.certificate import (
    certificate_dependency_edge,
    certificate_identity_edges,
    certificate_node,
)
from .authority import ExistingAuthorityAdapter
from .cache import VerificationCache, build_verification_cache_key, make_cache_entry
from .certificate_issuer import DerivedCertificateIssuer
from .contracts import (
    AssuranceBundle,
    AssuranceSemanticDiff,
    CertificateReuseDecision,
    EquivalenceResult,
    FullVerificationResult,
    IncrementalVerificationResult,
    ReverificationRunRecord,
    ReverificationScope,
    VerificationDependencyClosure,
)
from .dependency_closure import VerificationDependencyClosureAnalyzer
from .equivalence import IncrementalFullEquivalenceChecker
from .executor import (
    EXECUTOR_VERSION,
    SelectiveExecution,
    SelectiveReverificationExecutor,
)
from .fingerprints import dependency_set_fingerprint
from .oracle import FullVerificationOracle
from .persistence import ReverificationPersistenceService
from .reuse_policy import REUSE_POLICY_VERSION, StrictCertificateReusePolicy
from .scope import ReverificationScopeClassifier
from .semantic_diff import AssuranceSemanticDiffAnalyzer


SELECTOR_VERSION = "a_cham_reverification_scope_selector/1.0.0"


@dataclass(frozen=True, slots=True)
class ReverificationOutcome:
    run_id: str
    semantic_diff: AssuranceSemanticDiff
    closure: VerificationDependencyClosure
    scope: ReverificationScope
    reuse_decisions: tuple[CertificateReuseDecision, ...]
    execution: SelectiveExecution
    full_result: FullVerificationResult
    equivalence: EquivalenceResult
    derived_certificates: tuple[Any, ...]
    certificate_dependencies: tuple[Any, ...]
    derived_graph: ACTAHGraph | None
    persisted: bool

    @property
    def result(self) -> IncrementalVerificationResult:
        return self.execution.result


def _with_certificate_ids(
    result: IncrementalVerificationResult, certificate_ids: tuple[str, ...]
) -> IncrementalVerificationResult:
    payload = result.to_dict()
    payload["new_certificate_ids"] = list(certificate_ids)
    payload["result_hash"] = ""
    payload["result_hash"] = stable_hash(
        {
            key: value
            for key, value in payload.items()
            if key not in {"result_hash", "latency_ms"}
        }
    )
    for field in (
        "preserved_certificate_ids",
        "reused_source_certificate_ids",
        "new_certificate_ids",
        "rejected_reuse_decision_ids",
        "reverified_dependency_ids",
        "reverified_action_ids",
        "reverified_step_ids",
        "full_reverified_components",
        "warnings",
        "errors",
    ):
        payload[field] = tuple(payload[field])
    return IncrementalVerificationResult(**payload)


def _graph_with_derived_certificates(
    *,
    base_graph: ACTAHGraph,
    plan_version: Any,
    certificates: tuple[Any, ...],
    certificate_dependencies: tuple[Any, ...],
    compiled_at: str,
) -> ACTAHGraph:
    graph = base_graph
    action_nodes = {
        node.canonical_source_id: node
        for node in graph.nodes
        if node.node_type.value == "ACTION"
    }
    step_nodes = {
        node.canonical_source_id: node
        for node in graph.nodes
        if node.node_type.value == "PLAN_STEP"
    }
    dependency_nodes = {}
    for node in graph.nodes:
        dependency_id = node.payload.get("dependency_id")
        if dependency_id:
            dependency_nodes[str(dependency_id)] = node
    added_nodes = {}
    for certificate in certificates:
        node = certificate_node(certificate, plan_version, compiled_at=compiled_at)
        graph = graph.add_node(node)
        added_nodes[certificate.certificate_id] = node
    for certificate in certificates:
        node = added_nodes[certificate.certificate_id]
        for edge in certificate_identity_edges(
            certificate,
            node,
            action_nodes=action_nodes,
            plan_step_nodes=step_nodes,
            compiled_at=compiled_at,
        ):
            graph = graph.add_hyperedge(edge)
    for link in certificate_dependencies:
        certificate_node_value = added_nodes.get(link.certificate_id)
        dependency_node = dependency_nodes.get(link.dependency_id)
        if certificate_node_value is None or dependency_node is None:
            continue
        graph = graph.add_hyperedge(
            certificate_dependency_edge(
                link,
                certificate_node_value,
                dependency_node,
                compiled_at=compiled_at,
            )
        )
    lineage = list(graph.certificate_lineage)
    for certificate in certificates:
        source = certificate.provenance.get("derived_from_certificate_id")
        if source:
            lineage.append((str(source), certificate.certificate_id))
    return replace(
        graph,
        graph_id=f"ACTAH_REVERIFICATION_{stable_hash({'run': certificates[0].provenance.get('reverification_run_id') if certificates else plan_version.plan_version_id, 'certificates': [item.certificate_id for item in certificates]})[:24].upper()}",
        certificate_lineage=tuple(sorted(set(lineage))),
        created_at=compiled_at,
        source_bundle_hash=stable_hash(
            {
                "base_source_bundle_hash": base_graph.source_bundle_hash,
                "derived_certificate_ids": [
                    item.certificate_id for item in certificates
                ],
            }
        ),
    )


class SelectiveReverificationService:
    def __init__(
        self,
        *,
        connection: Any | None = None,
        clock: Callable[[], Any] = lambda: "1970-01-01T00:00:00+00:00",
        config_hash: str | None = None,
        failure_hook: Callable[[str], None] | None = None,
    ) -> None:
        self.connection = connection
        self.clock = clock
        self.config_hash = config_hash or stable_hash(
            {
                "selector_version": SELECTOR_VERSION,
                "executor_version": EXECUTOR_VERSION,
                "reuse_policy_version": REUSE_POLICY_VERSION,
            }
        )
        self.failure_hook = failure_hook

    def run(
        self,
        *,
        old_bundle: AssuranceBundle,
        new_bundle: AssuranceBundle,
        authority: ExistingAuthorityAdapter,
        invalidation_result: Any | None = None,
        cache: VerificationCache | None = None,
        persist: bool = True,
    ) -> ReverificationOutcome:
        incremental_started = perf_counter()
        created_at = utc_iso(self.clock())
        analyzer = AssuranceSemanticDiffAnalyzer(clock=lambda: created_at)
        diff = analyzer.analyze(
            old_bundle=old_bundle,
            new_bundle=new_bundle,
            invalidation_result=invalidation_result,
        )
        closure = VerificationDependencyClosureAnalyzer().analyze(
            old_graph=old_bundle.graph,
            new_graph=new_bundle.graph,
            semantic_diff=diff,
            invalidation_result=invalidation_result,
        )
        scope = ReverificationScopeClassifier().classify(
            old_bundle=old_bundle,
            new_bundle=new_bundle,
            semantic_diff=diff,
            closure=closure,
            invalidation_result=invalidation_result,
        )
        policy = StrictCertificateReusePolicy(clock=lambda: created_at)
        decisions = policy.evaluate_all(
            source_certificates=old_bundle.certificates,
            old_bundle=old_bundle,
            new_bundle=new_bundle,
            semantic_diff=diff,
            invalidation_result=invalidation_result,
        )
        rejected_actions = {
            item.target_action_id
            for item in decisions
            if item.target_action_id is not None
            and item.decision.value != "REUSE_ALLOWED"
            and item.target_action_id in scope.reuse_eligible_action_ids
        }
        if rejected_actions:
            scope_payload = scope.to_dict()
            scope_payload["reuse_eligible_action_ids"] = tuple(
                item
                for item in scope.reuse_eligible_action_ids
                if item not in rejected_actions
            )
            scope_payload["reverify_action_ids"] = tuple(
                sorted({*scope.reverify_action_ids, *rejected_actions})
            )
            for field, value in tuple(scope_payload.items()):
                if isinstance(value, list):
                    scope_payload[field] = tuple(value)
            scope_payload["scope_id"] = ""
            scope_payload["scope_hash"] = ""
            scope_payload["scope_id"] = (
                f"REVSCOPE_{stable_hash({key: value for key, value in scope_payload.items() if key not in {'scope_id', 'scope_hash'}})[:24].upper()}"
            )
            scope_payload["scope_hash"] = stable_hash(
                {
                    key: value
                    for key, value in scope_payload.items()
                    if key != "scope_hash"
                }
            )
            scope = ReverificationScope(**scope_payload)
        run_id = f"REVRUN_{stable_hash({'old': old_bundle.bundle_hash, 'new': new_bundle.bundle_hash, 'diff': diff.semantic_diff_hash, 'scope': scope.scope_hash, 'config': self.config_hash})[:24].upper()}"
        if cache is None:
            cache = VerificationCache(clock=self.clock)
        execution = SelectiveReverificationExecutor().execute(
            old_bundle=old_bundle,
            new_bundle=new_bundle,
            semantic_diff_id=diff.diff_id,
            scope=scope,
            reuse_decisions=decisions,
            cache=cache,
            authority=authority,
            run_id=run_id,
        )
        execution = SelectiveExecution(
            result=replace(
                execution.result,
                latency_ms=(perf_counter() - incremental_started) * 1000.0,
            ),
            cache_lookups=execution.cache_lookups,
        )
        full_result = FullVerificationOracle().verify(
            bundle=new_bundle,
            authority=authority,
            run_id=f"FULL_{run_id}",
        )
        equivalence = IncrementalFullEquivalenceChecker().compare(
            incremental_result=execution.result,
            full_result=full_result,
        )
        derived_certificates: tuple[Any, ...] = ()
        derived_links: tuple[Any, ...] = ()
        derived_graph: ACTAHGraph | None = None
        result = execution.result
        if equivalence.equivalent and result.incremental_verdict == "VERIFIED":
            derived_certificates, derived_links = DerivedCertificateIssuer(
                clock=lambda: created_at
            ).issue(
                old_bundle=old_bundle,
                new_bundle=new_bundle,
                incremental_result=result,
                reuse_decisions=decisions,
            )
            result = _with_certificate_ids(
                result,
                tuple(item.certificate_id for item in derived_certificates),
            )
            execution = SelectiveExecution(
                result=result, cache_lookups=execution.cache_lookups
            )
            if derived_certificates:
                derived_graph = _graph_with_derived_certificates(
                    base_graph=new_bundle.graph,
                    plan_version=new_bundle.plan_version,
                    certificates=derived_certificates,
                    certificate_dependencies=derived_links,
                    compiled_at=created_at,
                )
                report = derived_graph.validate(at_time=created_at)
                if report.errors:
                    raise ValueError(
                        "derived ACTAH graph is invalid: "
                        + ",".join(report.error_codes)
                    )

        cache_entries = []
        for certificate in derived_certificates:
            if (
                certificate.certificate_type != "ACTION"
                or certificate.action_id not in result.reverified_action_ids
            ):
                continue
            key = build_verification_cache_key(
                new_bundle,
                action_id=str(certificate.action_id),
                verifier_name=certificate.verifier_name,
                verifier_version=certificate.verifier_version,
            )
            cache_entries.append(
                make_cache_entry(
                    key=key,
                    source_certificate=certificate,
                    verification_result={
                        "verdict": result.action_verdicts.get(
                            str(certificate.action_id), "UNKNOWN"
                        ),
                        "action_id": certificate.action_id,
                        "reverification_run_id": run_id,
                    },
                    valid_until=certificate.valid_until,
                    created_at=created_at,
                )
            )
        if self.connection is None or not persist:
            for entry in cache_entries:
                cache.put(entry)
            persisted = False
        else:
            record = ReverificationRunRecord(
                run_id=run_id,
                old_plan_version_id=old_bundle.plan_version.plan_version_id,
                new_plan_version_id=new_bundle.plan_version.plan_version_id,
                semantic_diff_hash=diff.semantic_diff_hash,
                scope_hash=scope.scope_hash,
                graph_fingerprint_old=old_bundle.graph.fingerprint(),
                graph_fingerprint_new=new_bundle.graph.fingerprint(),
                dependency_hash_old=dependency_set_fingerprint(old_bundle.dependencies),
                dependency_hash_new=dependency_set_fingerprint(new_bundle.dependencies),
                cache_hits=result.cache_hits,
                cache_misses=result.cache_misses,
                cache_rejections=result.cache_rejections,
                preserved_certificate_ids=result.preserved_certificate_ids,
                source_certificate_ids=result.reused_source_certificate_ids,
                new_certificate_ids=result.new_certificate_ids,
                reverified_object_ids=tuple(
                    sorted(
                        {
                            *result.reverified_action_ids,
                            *result.reverified_step_ids,
                            *result.reverified_dependency_ids,
                        }
                    )
                ),
                full_fallback_used=result.full_fallback_used,
                incremental_verdict=result.incremental_verdict,
                full_verdict=full_result.full_verdict,
                equivalent=equivalence.equivalent,
                unsafe_acceptance=equivalence.unsafe_incremental_acceptance,
                selector_version=SELECTOR_VERSION,
                executor_version=EXECUTOR_VERSION,
                reuse_policy_version=REUSE_POLICY_VERSION,
                config_hash=self.config_hash,
                result_payload={
                    "semantic_diff": diff.to_dict(),
                    "closure": closure.to_dict(),
                    "scope": scope.to_dict(),
                    "incremental": result.to_dict(),
                    "full": full_result.to_dict(),
                    "equivalence": equivalence.to_dict(),
                },
                created_at=created_at,
            )
            already_exists = ReverificationPersistenceService(
                self.connection, failure_hook=self.failure_hook
            ).persist(
                record=record,
                semantic_diff=diff,
                scope=scope,
                reuse_decisions=decisions,
                execution=execution,
                full_result=full_result,
                equivalence=equivalence,
                derived_certificates=derived_certificates,
                certificate_dependencies=derived_links,
                cache_entries=tuple(cache_entries),
                derived_graph=derived_graph,
            )
            persisted = not already_exists
        return ReverificationOutcome(
            run_id=run_id,
            semantic_diff=diff,
            closure=closure,
            scope=scope,
            reuse_decisions=decisions,
            execution=execution,
            full_result=full_result,
            equivalence=equivalence,
            derived_certificates=derived_certificates,
            certificate_dependencies=derived_links,
            derived_graph=derived_graph,
            persisted=persisted,
        )


__all__ = [
    "SELECTOR_VERSION",
    "ReverificationOutcome",
    "SelectiveReverificationService",
]
