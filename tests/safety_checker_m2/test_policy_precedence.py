from fire_agent_demo.runtime.stages.safety.checker.models import (
    FailureEffect,
    ObligationResult,
    ObligationType,
    SafetyObligation,
)
from fire_agent_demo.runtime.stages.safety.checker.precedence import decide_from_obligations


def _result(name: str, effect: FailureEffect, satisfied: bool = False) -> ObligationResult:
    return ObligationResult(
        obligation=SafetyObligation(
            obligation_id=name,
            obligation_type=ObligationType.EVIDENCE,
            scope="global",
            severity="critical",
            policy_id="POLICY_PROOF_SUPPORT_M2",
            failure_effect=effect,
        ),
        satisfied=satisfied,
        reason_code=name.lower(),
    )


def test_hard_block_cannot_be_outvoted_by_many_satisfied_signals() -> None:
    results = [_result("HARD", FailureEffect.HARD_BLOCK)] + [
        _result(f"PASS_{index}", FailureEffect.WARNING, satisfied=True)
        for index in range(100)
    ]
    assert decide_from_obligations(results).value == "blocked"


def test_fail_closed_precedes_hard_block_and_warning_does_not_escalate() -> None:
    assert decide_from_obligations(
        [_result("HARD", FailureEffect.HARD_BLOCK), _result("FAIL", FailureEffect.FAIL_CLOSED)]
    ).value == "unavailable_fail_closed"
    assert decide_from_obligations([_result("WARN", FailureEffect.WARNING)]).value == "approved"
