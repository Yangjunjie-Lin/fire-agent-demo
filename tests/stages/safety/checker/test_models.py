from fire_agent_demo.runtime.stages.safety.checker.models import (
    ConflictStatus,
    FailureEffect,
    FreshnessStatus,
    SafetyDecisionStatus,
    SupportStatus,
)


def test_canonical_enums_are_closed_and_stable() -> None:
    assert [item.value for item in SafetyDecisionStatus] == [
        "approved",
        "approved_with_confirmation",
        "revision_required",
        "blocked",
        "unavailable_fail_closed",
    ]
    assert {item.value for item in FailureEffect} == {
        "warning",
        "confirmation_required",
        "revision_required",
        "hard_block",
        "fail_closed",
    }
    assert SupportStatus.CONTRADICTED.value == "contradicted"
    assert FreshnessStatus.UNKNOWN.value == "unknown"
    assert ConflictStatus.CRITICAL_UNRESOLVED.value == "critical_unresolved"
