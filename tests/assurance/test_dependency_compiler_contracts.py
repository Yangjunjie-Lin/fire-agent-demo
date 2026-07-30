from __future__ import annotations

import json
from pathlib import Path

import pytest

from fire_agent_demo.runtime.assurance.contracts.common import ContractValidationError
from fire_agent_demo.runtime.assurance.dependency import (
    CandidateStatus,
    DependencyCompiler,
    DependencyCompilerConfig,
)
from fire_agent_demo.runtime.assurance.dependency.contracts import (
    DependencyCandidate,
    stable_candidate_id,
)
from fire_agent_demo.runtime.assurance.dependency.deduplication import (
    deduplicate_candidates,
)
from fire_agent_demo.runtime.assurance.dependency.evaluation import load_gold_cases
from fire_agent_demo.runtime.assurance.dependency.grouping import (
    compile_logical_groups,
)
from fire_agent_demo.runtime.assurance.dependency.normalization import (
    normalize_candidates,
)


GOLD = Path("tests/fixtures/a_cham/dependency_gold/formal_cases.json")
FIXED_TIME = "2026-01-02T03:04:05+00:00"


def _case(case_id: str):
    return next(item for item in load_gold_cases(GOLD) if item.case_id == case_id)


def _compile(case_id: str):
    case = _case(case_id)
    return DependencyCompiler(clock=lambda: FIXED_TIME).compile(
        plan_version=case.plan_version,
        normalized_runtime_result=case.normalized_result,
        state_snapshot=case.state_snapshot,
        source_bundle=case.source_bundle,
    )


def test_candidate_round_trip_lifecycle_and_stable_identity():
    candidate = _compile("FORMAL_01").candidates[0]
    assert DependencyCandidate.from_dict(json.loads(candidate.to_json())) == candidate
    assert candidate.candidate_id == stable_candidate_id(candidate.to_dict())
    for status in CandidateStatus:
        evolved = candidate.evolve(candidate_status=status.value)
        assert evolved.candidate_status == status.value
        assert evolved.candidate_id == candidate.candidate_id


def test_candidate_rejects_invalid_enum_interval_schema_and_probability():
    candidate = _compile("FORMAL_01").candidates[0]
    for field, value in (
        ("candidate_status", "ACCEPTED_BY_LLM"),
        ("dependency_type", "UNSCHEMATIZED"),
        ("confidence", 1.1),
        ("schema_version", "future"),
    ):
        payload = candidate.to_dict()
        payload[field] = value
        payload["candidate_id"] = stable_candidate_id(payload)
        with pytest.raises(ContractValidationError):
            DependencyCandidate.from_dict(payload)
    with pytest.raises(ContractValidationError, match="interval is reversed"):
        candidate.evolve(
            valid_from="2026-01-03T00:00:00+00:00",
            valid_until="2026-01-02T00:00:00+00:00",
        )


def test_catalog_external_action_is_rejected_without_action_creation():
    case = _case("FORMAL_01")
    external = (
        _compile("FORMAL_01")
        .candidates[0]
        .evolve(action_id="ACT_OUTSIDE_CATALOG", plan_step_id=None)
    )
    normalized = normalize_candidates(
        (external,),
        source_bundle=case.source_bundle,
        plan_steps=tuple(case.plan_version.plan_steps),
    )
    assert normalized[0].candidate_status == "REJECTED"
    assert "ACTION_ALIAS_FAILURE" in normalized[0].validation_reason_codes
    assert "ACT_OUTSIDE_CATALOG" not in {
        item["action_id"] for item in case.source_bundle.action_catalog
    }


def test_dedup_is_exact_and_version_snapshot_scope_sensitive():
    candidate = _compile("FORMAL_01").candidates[0]
    exact = deduplicate_candidates((candidate, candidate))
    assert len(exact.candidates) == 1
    assert exact.duplicate_candidate_ids == (candidate.candidate_id,)

    other_version = candidate.evolve(source_version="rule-v2")
    other_snapshot = candidate.evolve(snapshot_id="SNP_OTHER")
    scoped = deduplicate_candidates((candidate, other_version, other_snapshot))
    assert len(scoped.candidates) == 3
    assert not scoped.duplicate_candidate_ids
    assert not scoped.conflicted_candidate_ids


def test_support_block_conflict_is_preserved_not_confidence_resolved():
    candidate = _compile("FORMAL_01").candidates[0]
    blocker = candidate.evolve(
        relation_type="BLOCKS",
        proposed_logical_group_key="BLOCK_RULE",
        proposed_logical_operator="NOT",
        confidence=0.1,
    )
    conflict = deduplicate_candidates((candidate, blocker))
    assert len(conflict.candidates) == 2
    assert all(item.proposed_status == "CONFLICTED" for item in conflict.candidates)
    assert len(conflict.conflicted_candidate_ids) == 2


@pytest.mark.parametrize(
    ("case_id", "operator"),
    [
        ("FORMAL_02", "AND"),
        ("FORMAL_04", "OR"),
        ("FORMAL_05", "NOT"),
        ("FORMAL_06", "THRESHOLD"),
    ],
)
def test_explicit_logical_groups_are_stable(case_id: str, operator: str):
    first = _compile(case_id)
    second = _compile(case_id)
    groups = [
        item for item in first.logical_groups if item.logical_operator == operator
    ]
    assert groups and all(item.valid for item in groups)
    assert groups == [
        item for item in second.logical_groups if item.logical_operator == operator
    ]


def test_invalid_single_member_or_group_is_rejected():
    candidate = (
        _compile("FORMAL_01")
        .candidates[0]
        .evolve(
            proposed_logical_group_key="INVALID_OR",
            proposed_logical_operator="OR",
        )
    )
    candidates, groups = compile_logical_groups((candidate,))
    assert groups[0].valid is False
    assert groups[0].error_codes == ("LOGICAL_GROUP_TOO_SMALL",)
    assert candidates[0].candidate_status == "REJECTED"


def test_stale_conflict_and_low_authority_are_never_promoted():
    stale = _compile("FORMAL_07").candidates[0]
    conflicted = _compile("FORMAL_08").candidates[0]
    low_authority = _compile("FORMAL_20").candidates
    assert stale.proposed_status == "UNKNOWN"
    assert stale.temporal_validation_status == "EXPIRED"
    assert conflicted.proposed_status == "CONFLICTED"
    assert all(item.candidate_status == "CONFLICTED" for item in low_authority)
    assert all(item.proposed_status == "CONFLICTED" for item in low_authority)


def test_config_rejects_invalid_thresholds_and_has_stable_hash():
    first = DependencyCompilerConfig()
    assert first.config_hash() == DependencyCompilerConfig().config_hash()
    with pytest.raises(ValueError, match=r"\[0,1\]"):
        DependencyCompilerConfig(support_score_threshold=-0.01)
