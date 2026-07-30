from __future__ import annotations

from itertools import product

from fire_agent_demo.runtime.assurance.graph import (
    AssuranceStatus,
    LogicalOperator,
    evaluate_four_valued_logic,
    safety_release_permitted,
)


VALUES = tuple(AssuranceStatus)


def test_and_truth_table_exhaustive_for_three_inputs():
    for statuses in product(VALUES, repeat=3):
        expected = (
            AssuranceStatus.INVALID
            if AssuranceStatus.INVALID in statuses
            else AssuranceStatus.CONFLICTED
            if AssuranceStatus.CONFLICTED in statuses
            else AssuranceStatus.UNKNOWN
            if AssuranceStatus.UNKNOWN in statuses
            else AssuranceStatus.VALID
        )
        assert evaluate_four_valued_logic(LogicalOperator.AND, statuses) is expected


def test_or_truth_table_exhaustive_for_three_inputs():
    for statuses in product(VALUES, repeat=3):
        expected = (
            AssuranceStatus.VALID
            if AssuranceStatus.VALID in statuses
            else AssuranceStatus.INVALID
            if all(item is AssuranceStatus.INVALID for item in statuses)
            else AssuranceStatus.CONFLICTED
            if AssuranceStatus.CONFLICTED in statuses
            else AssuranceStatus.UNKNOWN
        )
        assert evaluate_four_valued_logic(LogicalOperator.OR, statuses) is expected


def test_not_truth_table_is_exact():
    expected = {
        AssuranceStatus.VALID: AssuranceStatus.INVALID,
        AssuranceStatus.INVALID: AssuranceStatus.VALID,
        AssuranceStatus.UNKNOWN: AssuranceStatus.UNKNOWN,
        AssuranceStatus.CONFLICTED: AssuranceStatus.CONFLICTED,
    }
    for status, verdict in expected.items():
        assert evaluate_four_valued_logic(LogicalOperator.NOT, (status,)) is verdict


def test_threshold_truth_table_exhaustive_for_k_2_n_3():
    for statuses in product(VALUES, repeat=3):
        valid = statuses.count(AssuranceStatus.VALID)
        possible = valid + statuses.count(AssuranceStatus.UNKNOWN) + statuses.count(AssuranceStatus.CONFLICTED)
        expected = (
            AssuranceStatus.VALID
            if valid >= 2
            else AssuranceStatus.INVALID
            if possible < 2
            else AssuranceStatus.CONFLICTED
            if AssuranceStatus.CONFLICTED in statuses
            else AssuranceStatus.UNKNOWN
        )
        assert evaluate_four_valued_logic(
            LogicalOperator.THRESHOLD, statuses, threshold_k=2
        ) is expected


def test_unknown_and_conflicted_are_fail_closed():
    assert not safety_release_permitted(AssuranceStatus.UNKNOWN)
    assert not safety_release_permitted(AssuranceStatus.CONFLICTED)
    assert safety_release_permitted(AssuranceStatus.VALID)
