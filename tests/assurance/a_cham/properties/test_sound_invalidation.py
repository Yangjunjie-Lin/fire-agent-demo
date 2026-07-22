from __future__ import annotations

from tests.assurance.test_invalidation_engine import (
    _bundle,
    _event,
    _or_bundle,
    _propagate,
)


def test_or_alternative_prevents_unsound_certificate_revocation(assurance_db):
    bundle = _bundle(assurance_db)
    original, dependencies, links, graph = _or_bundle(bundle)
    event = _event(bundle, "EVIDENCE_CONTRADICTED", original, new_status="INVALID")
    result = _propagate(
        bundle, event, graph=graph, dependencies=dependencies, links=links
    )
    assert not result.revoked_certificate_ids
    assert not result.affected_action_ids


def test_fixed_point_reaches_certificate_and_release_when_all_or_paths_fail(assurance_db):
    bundle = _bundle(assurance_db)
    original, dependencies, links, graph = _or_bundle(
        bundle, alternative_status="INVALID"
    )
    event = _event(bundle, "EVIDENCE_CONTRADICTED", original, new_status="INVALID")
    result = _propagate(
        bundle, event, graph=graph, dependencies=dependencies, links=links
    )
    assert result.affected_action_ids
    assert result.revoked_certificate_ids
    assert not result.plan_release_eligibility_after
    assert result.propagation_trace
