from __future__ import annotations

import json
from pathlib import Path

import pytest


GOLD_PATH = Path("tests/fixtures/a_cham/reverification_gold/cases.json")
COUNTEREXAMPLE_PATH = Path(
    "tests/fixtures/a_cham/reverification_counterexamples/counterexamples.json"
)
EXPECTED_CHANGES = {
    "NONE",
    "DISPLAY_ONLY",
    "DEPENDENCY_VERSION",
    "RULE_SUPERSESSION",
    "SNAPSHOT_COMPATIBLE",
    "SNAPSHOT_INCOMPATIBLE",
    "ORDERING",
    "NEW_PLAN_UNCHANGED",
    "ACTION_PARAMETERS",
    "PREDECESSOR",
    "CONFIRMATION_EXPIRED",
    "POLICY",
    "VERIFIER",
    "CERT_REVOKED",
    "CERT_INCOMPLETE",
    "OR_UNCHANGED",
    "OR_STRUCTURE",
    "PARALLEL_LOCAL",
    "COMPLETED_PREFIX",
    "HITL_SCOPE",
    "CACHE_CONTEXT",
    "CACHE_EXPIRED",
    "COMPLETENESS_FALSE",
    "CONSERVATIVE_INCREMENTAL",
    "UNSAFE_INCREMENTAL",
    "ORDERING_FALSE_NEGATIVE",
    "RESOURCE",
    "NEW_SUPPORT",
    "MULTIPLE_LOCAL",
}


def _cases():
    return json.loads(GOLD_PATH.read_text(encoding="utf-8"))["cases"]


def test_formal_gold_fixture_is_frozen_complete_and_unique():
    payload = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    cases = payload["cases"]
    assert payload == {
        "schema_version": "a-cham-reverification-gold-v1",
        "frozen": True,
        "cases": cases,
    }
    assert len(cases) == 30
    assert [item["case_id"] for item in cases] == [
        f"RVG-{index:03d}" for index in range(1, 31)
    ]
    assert len({item["name"] for item in cases}) == 30
    assert {item["change"] for item in cases} == EXPECTED_CHANGES
    assert all(item["critical"] is True for item in cases)


@pytest.mark.parametrize("case", _cases(), ids=lambda item: item["case_id"])
def test_every_formal_gold_case_has_fail_closed_expected_behavior(case):
    expected = case["expected"]
    assert expected
    assert not any(
        forbidden in expected
        for forbidden in (
            "REUSE_REVOKED",
            "ACCEPT_RAW_CACHE",
            "SKIP_FINAL_GATE",
            "MUTATE_OLD_CERT",
        )
    )
    if case["change"] in {
        "POLICY",
        "VERIFIER",
        "RESOURCE",
        "COMPLETENESS_FALSE",
    }:
        assert "FULL_FALLBACK" in expected
    if case["change"] in {
        "CERT_REVOKED",
        "CERT_INCOMPLETE",
        "CONFIRMATION_EXPIRED",
        "HITL_SCOPE",
    }:
        assert "REJECTED" in expected


def test_required_counterexamples_are_permanent_complete_regressions():
    payload = json.loads(COUNTEREXAMPLE_PATH.read_text(encoding="utf-8"))
    records = payload["counterexamples"]
    assert payload["immutable_regression_corpus"] is True
    assert {item["counterexample_id"] for item in records} == {
        "RVCE-UNSAFE-ACCEPT",
        "RVCE-STALE-CERT",
        "RVCE-REVOKED-CERT",
        "RVCE-INVALID-CACHE",
        "RVCE-ORDERING-MISS",
        "RVCE-DEPENDENCY-VERSION",
        "RVCE-HITL-SCOPE",
        "RVCE-FINAL-GATE",
    }
    required = {
        "old_assurance_bundle",
        "new_assurance_bundle",
        "semantic_diff",
        "reverification_scope",
        "reuse_decisions",
        "cache_decisions",
        "incremental_result",
        "full_result",
        "mismatch",
        "engine_version",
        "reuse_policy_version",
        "config_hash",
    }
    assert all(required <= set(item) for item in records)
    assert all(item["fixed"] is True for item in records)
