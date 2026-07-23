# Soundness Properties v1

## Definitions

Let `G_t` be the immutable ACTAH graph, `D_t` the Prompt 5 dependency set,
`e` an admitted authoritative change, and `closure(e)` the deterministic
forward impact closure. Let `support(c)` be the direct/transitive dependency
set bound to certificate `c`.

Sound Invalidation for Prompt 6 is:

```text
support(c) intersects invalid_or_unresolved(closure(e))
and c is safety relevant
implies disposition(c) in {REVOKE, RECHECK_REQUIRED}
```

No Stale Plan Persistence is:

```text
critical_assurance_lost(plan, e)
implies current_release_eligibility(plan, after e) = false
```

`current` is lifecycle state; the historical Final Gate fact remains intact.

## Assumptions

1. Prompt 5 enumerates every safety-critical dependency and hard blocker in the
   frozen structured-source scope.
2. Event admission and exact subject/version/snapshot/field mapping are correct.
3. ACTAH relation, logical-group, authority and temporal semantics are correct.
4. CertificateDependency bindings cover their issue-time proof supports.
5. The event and source ordering are authoritative and UTC timestamps are valid.

The implementation exposes assumption 1 as
`dependency_completeness_assumption_satisfied`. When false, theorem
preconditions are false, release is withheld and affected certificates are at
least RECHECK_REQUIRED. No complete-closure claim is made.

## Proof sketch and implementation mapping

Exact mapping seeds every changed canonical dependency under assumptions 1 and
2. Monotone status transitions prevent recovery within the run. Complete
logical reevaluation preserves a path only for a valid OR alternative and
otherwise propagates the strongest frozen failure status. Finite forward
Action/step closure reaches every structurally dependent PlanStep. Certificate
classification checks both effective dependency links and Action/plan status,
so a critical affected certificate cannot be PRESERVE. Finally, release is the
conjunction of prior eligibility, completeness, absence of hard/critical loss
and an unaffected plan certificate. This establishes the properties for the
bounded assumptions, not for hidden real-world causality.

| Property part | Implementation | Test evidence |
| --- | --- | --- |
| authoritative event | `admission.py`, `contracts.py` | type/scope/time/version/authority/duplicate negatives |
| exact direct mapping | `mapper.py` | subject/version/snapshot/field/unrelated cases |
| monotone logic | `transitions.py`, `logic.py` | 676 exhaustive 1-4 member AND/OR cases plus NOT/THRESHOLD cases |
| finite impact closure | `engine.py` | determinism, cycle, downstream and parallel tests |
| no unsafe preservation | `oracle.py`, `differential.py` | all eight frozen events; unsafe preservation 0 |
| immutable revocation | `revocation.py`, migration 004, `service.py` | rollback, immutability and duplicate-run tests |
| release revocation | `engine.py`, lifecycle query | release true to false and stale survival 0 |

## Current status and limitations

The frozen formal event set reports Critical Invalidation Recall 1.000, Hard
Block Invalidation Recall 1.000, Unsafe Preservation Rate 0.000, Stale
Certificate Survival Rate 0.000 and zero critical incremental/full mismatch.
These are executable finite-model results. They are not a machine-checked proof,
do not cover implicit dependencies absent from Prompt 5 sources, and do not
establish repair soundness, selective re-verification equivalence or DAP-Bench
external validity.

## Prompt 8 conditional repair properties

Let `P` be a complete `MARPProblem`, `H(P, pi)` the conjunction of compiled
hard constraints for candidate `pi`, `V(pi)` the conjunction of existing ESCP,
Safety, HITL and Final Gate acceptance, and `L(pi)` the persisted new lifecycle.

Hard Obligation Preservation is:

```text
REPAIR_ACCEPTED(P, pi) implies H(P, pi) and all O_h(P) are restored
```

No Unsafe Repair Release is:

```text
not V(pi) implies not REPAIR_ACCEPTED(P, pi) and no L(pi)
```

Minimum Assurance Restoration for the exact oracle is:

```text
status(pi*) = OPTIMAL implies
  H(P, pi*) and for every feasible pi: C(pi*) <= C(pi)
```

No Old Certificate Resurrection is:

```text
old_certificate.status = REVOKED before repair
implies old_certificate.status = REVOKED after repair
```

The implementation maps `H` to the single `MARPConstraintCompiler` plus the
CP-SAT structural encoding, `C` to the same eight-cost linear and output
decomposition, `V` to the existing authority pipeline, and `L` to one accepted
transaction. Incomplete graph/snapshot provenance, invalid catalog/precondition
facts, pending verification/HITL, block-only, timeout and infeasibility cannot
create `L`.

The frozen finite evidence reports 1.000 accepted hard-obligation coverage,
0.000 unsafe acceptance and 0.000 exact small-instance gap. These are
executable finite-model results under the prior assumptions, not a
machine-checked theorem. Hidden dependencies, unmodeled action equivalence,
weight validity, selective verification equivalence and external validity are
explicitly outside the Prompt 8 claim.

## Prompt 9 conditional equivalence property

Let `I(old,new)` be the selective result and `F(new)` the independent full
oracle. Under complete semantic diff/closure, valid strict reuse conditions and
the existing authority contracts:

```text
I.release = true implies
  I.action/obligation/dependency/safety/hitl/final/release verdicts
  = F.action/obligation/dependency/safety/hitl/final/release verdicts
```

The implementation maps this predicate to `IncrementalFullEquivalenceChecker`;
the oracle reads neither cache nor incremental output. A mismatch is persisted,
blocks derived certificate issuance and remains in the permanent regression
corpus. The finite model and five-replay fixture report zero critical mismatch,
but hidden dependencies and external validity keep this conditional rather
than a machine-checked theorem.

## Prompt 10 evaluation mapping

The four frozen properties are evaluated as separate DAP-Bench endpoints:
sound invalidation, no stale plan persistence, repair soundness, and
incremental-full equivalence. Formal `ORACLE_GOLD` cases use the independent
finite-state oracle; curated `UNKNOWN_GOLD` labels are excluded from hard
correctness. The stage report retains counterexamples and never converts
supplementary external language quality into a safety oracle.
