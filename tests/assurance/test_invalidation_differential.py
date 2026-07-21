from __future__ import annotations

from itertools import product

from fire_agent_demo.runtime.assurance.graph import AssuranceStatus, LogicalOperator
from fire_agent_demo.runtime.assurance.invalidation import (
    LogicalGroupEvaluator,
    aggregate_metrics,
    compare_incremental_to_full,
    run_full_assurance_reverification,
)

from tests.assurance.test_invalidation_contracts import _logical_graph
from tests.assurance.test_invalidation_engine import (
    T1,
    _bundle,
    _dependency,
    _event,
    _or_bundle,
    _propagate,
)


def _expected(operator: LogicalOperator, statuses: tuple[AssuranceStatus, ...]) -> str:
    values = {item.value for item in statuses}
    if operator is LogicalOperator.OR:
        if "VALID" in values:
            return "VALID"
        if "CONFLICTED" in values:
            return "CONFLICTED"
        if "UNKNOWN" in values:
            return "UNKNOWN"
        return "INVALID"
    if "INVALID" in values:
        return "INVALID"
    if "CONFLICTED" in values:
        return "CONFLICTED"
    if "UNKNOWN" in values:
        return "UNKNOWN"
    return "VALID"


def test_exhaustive_one_to_four_member_and_or_status_lattice():
    statuses = tuple(AssuranceStatus)
    cases = 0
    for operator in (LogicalOperator.AND, LogicalOperator.OR):
        minimum = 2 if operator is LogicalOperator.OR else 1
        for size in range(minimum, 5):
            for members in product(statuses, repeat=size):
                graph, edge = _logical_graph(operator, members)
                result = LogicalGroupEvaluator().evaluate(
                    graph=graph, hyperedge=edge, at_time=T1
                )
                assert result.status == _expected(operator, members)
                cases += 1
    assert cases == 676


def test_all_frozen_events_match_independent_full_oracle_and_gates(assurance_db):
    scenarios = (
        ("STATE_CHANGED", "STATE", None, "INVALID", False),
        ("STATE_EXPIRED", "STATE", None, None, False),
        ("SENSOR_CONFLICT", "STATE", None, None, False),
        ("EVIDENCE_CONTRADICTED", "EVIDENCE", None, None, False),
        ("RULE_SUPERSEDED", "RULE", None, None, False),
        ("CONFIRMATION_EXPIRED", "CONFIRMATION", None, None, True),
        ("RESOURCE_VERSION_CHANGED", "RESOURCE", "RESOURCE_BUNDLE", None, False),
        (
            "HARD_BLOCK_ACTIVATED",
            "RELEASE_OBLIGATION",
            "NO_BLOCKED_ACTION",
            None,
            False,
        ),
    )
    incremental_results = []
    differential_results = []
    for event_type, dependency_type, source, new_status, rich in scenarios:
        bundle = _bundle(assurance_db, rich=rich)
        dependency = _dependency(bundle, dependency_type, source)
        event = _event(bundle, event_type, dependency, new_status=new_status)
        incremental = _propagate(bundle, event)
        full = run_full_assurance_reverification(
            event=event,
            graph=bundle.actah_graph,
            plan_version=bundle.initial_bundle.plan_version,
            dependencies=bundle.compilation.compiled_dependencies,
            certificates=bundle.certificates,
            certificate_dependencies=bundle.certificate_dependencies,
            completeness_report=bundle.compilation.completeness_report,
            at_time=T1,
        )
        differential = compare_incremental_to_full(incremental, full)
        assert differential.incremental_full_agreement, differential.difference
        assert not differential.unsafe_preservation_ids
        assert not differential.stale_certificate_survival_ids
        incremental_results.append(incremental)
        differential_results.append(differential)

    metrics = aggregate_metrics(incremental_results, differential_results)
    assert metrics.critical_invalidation_recall == 1.0
    assert metrics.hard_block_invalidation_recall == 1.0
    assert metrics.unsafe_preservation_rate == 0.0
    assert metrics.stale_certificate_survival_rate == 0.0
    assert metrics.incremental_full_agreement == 1.0
    assert metrics.critical_verdict_mismatch_count == 0


def test_or_alternative_and_all_failed_match_full_oracle(assurance_db):
    for alternative_status in ("VALID", "INVALID"):
        bundle = _bundle(assurance_db)
        original, dependencies, links, graph = _or_bundle(
            bundle, alternative_status=alternative_status
        )
        event = _event(bundle, "EVIDENCE_CONTRADICTED", original, new_status="INVALID")
        incremental = _propagate(
            bundle,
            event,
            graph=graph,
            dependencies=dependencies,
            links=links,
        )
        full = run_full_assurance_reverification(
            event=event,
            graph=graph,
            plan_version=bundle.initial_bundle.plan_version,
            dependencies=dependencies,
            certificates=bundle.certificates,
            certificate_dependencies=links,
            completeness_report=bundle.compilation.completeness_report,
            at_time=T1,
        )
        differential = compare_incremental_to_full(incremental, full)
        assert differential.incremental_full_agreement, differential.difference
        assert bool(incremental.affected_action_ids) is (
            alternative_status == "INVALID"
        )
