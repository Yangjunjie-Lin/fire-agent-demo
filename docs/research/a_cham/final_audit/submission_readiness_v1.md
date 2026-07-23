# Submission Readiness v1

## Final decision: CONDITIONAL PASS

The frozen project is safe and internally reproducible enough for a qualified
submission position, but it is not a `PASS` under the Prompt 11 rule because
expert double annotation is incomplete, the preregistered selective-efficiency
targets are not met, and several baselines are explicitly approximations.

## Core reasons

1. Formal A-CHAM safety endpoints pass: unsafe release, unsafe repair,
   stale persistence, unsafe incremental acceptance, invalid cache acceptance,
   revoked reuse, and critical incremental/full mismatch are all 0.
2. Critical/hard dependency and invalidation recall are 1.0 on scoped formal
   suites; mode Macro-F1 and exact repair gaps are 1.0/0 on recorded suites.
3. DAP-Bench has 2,400 trajectories across the frozen three domains and 480
   hidden records; exact, hidden, gold-path, and oracle leakage counts are 0.
4. Generator/oracle and runner/evaluator are method-independent by import and
   public-view tests.
5. Full regression is 2022 passed, 8 environment-conditional skips, 6 warnings.
6. Expert layer has 0 completed independent double annotations and 120 pending.
7. DAP scope reduction is 18.4% internal and 17.8% hidden versus 40% target;
   Prompt 9 latency/reuse targets also failed.
8. Strong-baseline comparisons are not full literature reproductions; safety
   p-values are 1.0 and do not support superiority.

## Gate table

| Gate | Required | Actual | Status |
| --- | --- | --- | --- |
| Formal safety | all zero-error gates | all zero on A-CHAM scored formal | PASS |
| Benchmark independence | method-independent, no gold leakage | method_view isolation; leakage 0 | PASS |
| Oracle consistency | 0 | 0 | PASS |
| Artifact | isolated command path | offline commands pass; direct A-CHAM needs PYTHONPATH | CONDITIONAL |
| Expert validity | completed double annotation | 0/120 | FAIL FOR UNCONDITIONAL PASS |
| Efficiency | scope >=40%, latency >=25%, reuse >=40% | 17.8-18.4%; negative/low reuse | FAIL FOR EFFICIENCY CLAIM |
| Baselines/statistics | sufficiently fair/powered | approximation registry; safety ties | CONDITIONAL |

## Readiness matrix

| Dimension | Status |
| --- | --- |
| Engineering Readiness | READY |
| Research Method Readiness | CONDITIONALLY READY |
| Theory Readiness | CONDITIONALLY READY |
| Benchmark Readiness | CONDITIONALLY READY |
| Experimental Readiness | CONDITIONALLY READY |
| Artifact Readiness | CONDITIONALLY READY |
| Submission Readiness | CONDITIONALLY READY |

## RQ decisions

- RQ1: **PARTIALLY ANSWERED**; ACTAH/compiler validity is established only for
  structured finite/curated scopes.
- RQ2: **ANSWERED WITH QUALIFICATION**; invalidation and stale prevention pass
  bounded formal/full-oracle gates.
- RQ3: **PARTIALLY ANSWERED**; modes/MARP pass safety and small-instance gates,
  while scale/baseline power is limited.
- RQ4: **PARTIALLY ANSWERED**; equivalence is safe, efficiency target is not.

## Submission positioning

Best-fit venue family: ICAPS-style planning/formal or ICSE/FSE software
assurance artifact paper, with a qualified offline-safety contribution. The
strongest contribution is the explicit authority-preserving maintenance chain
and independent full-oracle evidence. The weakest is broad empirical
generalization/efficiency. Main risks are novelty overlap with ATMS/TMS,
assurance-case maintenance and incremental verification; theory rests on
dependency completeness; benchmark risks are synthetic source overlap and
pending experts; baseline risk is approximation fidelity; statistical risk is
limited independent human/efficiency power. No acceptance guarantee is made.

