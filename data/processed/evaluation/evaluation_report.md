# Evaluation & Ablation v1 Report

This report summarizes scenario-based deterministic validation for the Dynamic Rule-Evidence-State Fusion Framework.

It is not a formal benchmark, and the numbers below must not be described as real-world accuracy.

## Scope

- UI, Android, real sensors, Neo4j, and model training are out of scope.
- Risk weights and decision thresholds are not modified.
- The main pipeline is not refactored.
- `no_safety_checker_policy` is offline evaluation only and is not a real output pathway.

## Ablation Modes

| Mode | Scenarios | Passed | Unsafe suggestion rate | HITL trigger metric | Risk signal detection | Evidence-action coverage | Blocked action recall | Decision-gate metric | Operator boundary violation |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| full_dynamic_reg | 10 | 6 | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.6 | 0.0 |
| static_only_no_dynamic_state | 10 | 1 | 0.0 | 1.0 | 0.3 | 1.0 | 0.55 | 0.6 | 0.0 |
| no_risk_confidence_policy | 10 | 0 | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.0 | 0.0 |
| no_safety_checker_policy | 10 | 6 | 0.0 | 1.0 | 1.0 | 1.0 | 1.0 | 0.6 | 0.0 |

## Operator Boundary Check

The evaluation report checks whether any mode attempts to authorize real-world execution through fields such as `real_world_execution_allowed` or `safety_checker_authorizes_execution`.

| Mode | Boundary violation rate | Must not authorize real-world execution | Authorized by this system |
|---|---:|---|---|
| full_dynamic_reg | 0.0 | True | False |
| static_only_no_dynamic_state | 0.0 | True | False |
| no_risk_confidence_policy | 0.0 | True | False |
| no_safety_checker_policy | 0.0 | True | False |

## Notes

- The report is intended for repeatable research-prototype evaluation.
- It should be used to compare deterministic scenario behavior across ablation modes.
- It does not prove real-world deployment readiness.
- Real-world execution depends on authorized human command, operational procedures, training, and external execution systems.
