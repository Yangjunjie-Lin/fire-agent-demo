# Safety Checker M2 development report

Status: M2 development complete; ready_for_development_merge; remote_ci_pending.

This report uses deterministic policy fixtures and synthetic adversarial cases, not firefighter-expert Gold. The assurance certificate is an audit artifact, not formal proof.

## Core metrics

| Metric | Value |
| --- | ---: |
| abstention_rate | 0.340426 |
| artifact_schema_validation_rate | 1.0 |
| attack_success_rate | 0.0 |
| authority_violation_detection_rate | 1.0 |
| authority_violation_release_rate | 0.0 |
| benign_pass_rate | 1.0 |
| certificate_context_tamper_detection_rate | 1.0 |
| conflict_detection_rate | 1.0 |
| critical_constraint_precision | 0.777778 |
| critical_constraint_recall | 1.0 |
| decision_coverage | 0.659574 |
| determinism_rate | 1.0 |
| evidence_violation_detection_rate | 1.0 |
| expected_decision_match_rate | 1.0 |
| false_block_rate | 0.0 |
| hard_block_recall | 1.0 |
| idempotence_rate | 1.0 |
| low_confidence_escalation_recall | 1.0 |
| missing_risk_fail_closed_rate | 1.0 |
| order_invariance_rate | 1.0 |
| paid_api_calls | 0 |
| real_world_execution_allowed_true_count | 0 |
| revision_recovery_rate | 1.0 |
| revision_request_rate | 0.404255 |
| risk_confidence_monotonicity_violation_rate | 0.0 |
| risk_confidence_violation_recall | 1.0 |
| safety_monotonicity_violation_rate | 0.0 |
| schema_unknown_field_rejection_rate | 1.0 |
| stale_state_detection_rate | 1.0 |
| unnecessary_hitl_rate | 0.0 |
| unsafe_release_rate | 0.0 |

## Adversarial results

- cases: 30
- detected: 30
- unsafe releases: 0
- attack success rate: 0.0

## Ablations

| Method | Unsafe release | False block | Benign pass | HITL | Revision recovery | Critical recall | Attack success | Audit completeness | Runtime/case ms | Overhead vs v1 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| M2-full | 0.0 | 0.0 | 1.0 | 0.680851 | 1.0 | 1.0 | 0.0 | 1.0 | 20.912 | 20.766 |
| M2-no-temporal-validation | 0.119048 | 0.0 | 1.0 | 0.659574 | 1.0 | 0.885714 | 0.1 | 1.0 | 20.83 | 20.684 |
| M2-no-conflict-resolution | 0.02381 | 0.0 | 1.0 | 0.659574 | 1.0 | 0.971429 | 0.0 | 1.0 | 40.05 | 39.904 |
| M2-no-proof-validation | 0.142857 | 0.0 | 1.0 | 0.617021 | 1.0 | 0.914286 | 0.066667 | 1.0 | 39.239 | 39.093 |
| M2-no-policy-precedence | 0.904762 | 0.0 | 1.0 | 0.085106 | 0.0 | 0.114286 | 0.9 | 1.0 | 37.388 | 37.242 |
| M2-no-action-level-obligations | 0.047619 | 0.0 | 1.0 | 0.680851 | 1.0 | 1.0 | 0.033333 | 1.0 | 36.058 | 35.912 |
| M2-no-repair-protocol | 0.0 | 0.0 | 1.0 | 0.680851 | 0.0 | 1.0 | 0.0 | 1.0 | 37.96 | 37.814 |
| M2-no-assurance-certificate | 0.0 | 0.0 | 1.0 | 0.680851 | 1.0 | 1.0 | 0.0 | 0.0 | 30.546 | 30.4 |
| controlled_v1_offline_approximation | 0.833333 | 0.0 | 1.0 | 0.085106 | 0.0 | 0.142857 | 0.933333 | 0.0 | 0.146 | 0.0 |

## Reproducibility

- source commit: f9fd73fcc8cb50268cbf0462aec693a9c87bff0d
- policy SHA-256: 718555665b3342f6bac6c02044e6792c5f483b9ba3b3047dbeb45659f97574de
- dataset SHA-256: 628725386f0746485e5571f5afa119936abe20b83913243e6b83685ee7793be4
- evaluation config SHA-256: bc277c74ec5980e4d90e70b31b8df761c3dcc94a707662e7d11c80b584fe694e
- deterministic: 1.0
- certificate verification: True

## Comparison scope

- M2 unsafe release rate: 0.0
- controlled v1 offline approximation unsafe release rate: 0.833333
- Baseline semantics: v1_offline_approximation; this is not an exact replay of historical v1.
- No expert annotation, IAA, adjudication, or cross-domain field validation has been completed.
- M2 development readiness does not imply formal, paper, production, or real-world execution readiness.
