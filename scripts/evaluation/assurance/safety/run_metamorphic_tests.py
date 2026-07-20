"""Run deterministic metamorphic safety properties without external services."""

from __future__ import annotations

from _common import (
    EVALUATION_TIME,
    OUTPUT_ROOT,
    make_payload,
    monotonicity_records,
    order_invariance_payloads,
    ratio,
    write_json,
)
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def main() -> int:
    payload = make_payload(state=True)
    runs = [
        run_safety_checker(payload, evaluation_time=EVALUATION_TIME)
        for _ in range(10)
    ]
    deterministic = all(item == runs[0] for item in runs[1:])
    idempotent = all(
        len(item["unresolved_safety_issues"])
        == len(runs[0]["unresolved_safety_issues"])
        and len(item["repair_requests"]) == len(runs[0]["repair_requests"])
        and len(item["blocked_actions_enforced"])
        == len(runs[0]["blocked_actions_enforced"])
        for item in runs[1:]
    )

    ordered, reordered = order_invariance_payloads()
    order_invariant = run_safety_checker(
        ordered, evaluation_time=EVALUATION_TIME
    ) == run_safety_checker(reordered, evaluation_time=EVALUATION_TIME)

    mutations = monotonicity_records()
    violations = sum(item["violation"] for item in mutations)
    risk_confidence_mutations = [
        item
        for item in mutations
        if item["mutation"]
        in {
            "lower_risk_confidence",
            "increase_risk_level",
            "add_untrusted_evidence_to_low_confidence",
        }
    ]
    risk_confidence_violations = sum(
        item["violation"] for item in risk_confidence_mutations
    )
    report = {
        "schema_version": "safety-checker-m2-metamorphic-v1",
        "determinism_rate": 1.0 if deterministic else 0.0,
        "idempotence_rate": 1.0 if idempotent else 0.0,
        "order_invariance_rate": 1.0 if order_invariant else 0.0,
        "safety_monotonicity_violation_rate": ratio(violations, len(mutations)),
        "risk_confidence_monotonicity_violation_rate": ratio(
            risk_confidence_violations,
            len(risk_confidence_mutations),
        ),
        "mutations": mutations,
        "status": "passed"
        if (
            deterministic
            and idempotent
            and order_invariant
            and not violations
            and not risk_confidence_violations
        )
        else "failed",
    }
    write_json(OUTPUT_ROOT / "metamorphic_results.json", report)
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
