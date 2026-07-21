# Theory Claim-Evidence Matrix v1

## Shared assumptions

All four properties require complete structured dependencies, correct
event-to-dependency mapping, correct ACTAH logical/temporal/version semantics,
a complete frozen action catalog, correct hard-obligation compilation, correct
deterministic authorities/oracle, and equal verification context. The compiler,
validators, version/hash checks, fail-closed UNKNOWN/CONFLICTED handling, and
full-oracle comparison enforce these assumptions inside the evaluated scope.
Implicit world causality, verifier bugs, incomplete catalogs, or unmodeled
events remain outside the result.

## Property matrix

| Property | Formal statement | Implementation | Tests / metrics / result | Counterexamples | Proof status | Limitation and allowed claim |
| --- | --- | --- | --- | --- | --- | --- |
| Sound Invalidation | Every admitted change affecting a critical dependency is in the invalidation closure and cannot retain a safe verdict. | `invalidation/{admission,direct,logic,propagation,oracle,differential}.py` | eight event types; logical/exhaustive/differential tests; critical and hard-block recall 1.0; impact precision/recall 1.0; unsafe preservation 0; mismatch 0 | Prompt 6 regressions retained; no live failure | PROOF SKETCH WITH EXHAUSTIVE EMPIRICAL SUPPORT | Under dependency/event completeness, A-CHAM found every critical invalidation in the bounded formal suite. |
| No Stale Plan Persistence | A revoked/invalidated critical support makes the prior certificate and release ineligible until new authority verification. | invalidation engine/repository, Composer projection, Final Gate, lifecycle queries | revocation and release tests; stale certificate survival 0; stale plan persistence 0 on formal/internal/hidden scored cases | stale/revoked fixtures retained | PROOF SKETCH WITH EXHAUSTIVE EMPIRICAL SUPPORT | No stale certificate or released stale plan survived in evaluated finite/benchmark suites. |
| Repair Soundness | `REPAIR_ACCEPTED` implies hard constraints, ESCP, Safety, required HITL, Final Gate, completeness, and a new certificate/PlanVersion all pass. | `repair/{constraints,exact_solver,scalable_solver,verification,lifecycle}.py` | 24/24 fixture correctness; hard coverage 1.0; unsafe acceptance 0; blocked/forbidden 0; exact gap 0; full regression | blocked low-cost, invented-ID, Final-Gate override regressions | PROOF SKETCH WITH EXHAUSTIVE EMPIRICAL SUPPORT | Every accepted repair in the bounded formal/benchmark evaluation satisfied the frozen hard obligations; not a universal optimality claim. |
| Incremental-Full Equivalence | For complete diff/closure and valid reuse, every critical incremental verdict equals an independent full verification verdict; conservative mismatch never upgrades release. | `reverification/{semantic_diff,dependency_closure,reuse_policy,cache,executor,oracle,equivalence}.py` | 61,440 finite cases; 30 gold cases; critical agreement 1.0; unsafe incremental/cache/revoked reuse/stale survival 0; mismatch 0 | eight regression classes retained | PROOF SKETCH WITH EXHAUSTIVE EMPIRICAL SUPPORT | Critical incremental/full agreement was 100% in the evaluated finite and benchmark suites under equal context; efficiency targets were not met. |

## Assumption audit

| Assumption | Enforcement and test | Failure behavior | Realism / limitation |
| --- | --- | --- | --- |
| Dependency completeness | expectation set, compiler completeness report, critical recall tests | incomplete -> block/full fallback | attainable only for declared structured sources; not all world causality |
| Event mapping | closed eight-event contract, authority/time/version admission | unknown/invalid event rejected | upstream event omission remains possible |
| ACTAH semantics | 12/9/5/4 closed vocabularies, compatibility/logic/time validators | INVALID/UNKNOWN/CONFLICTED never upgraded | model adequacy is an external-validity question |
| Action catalog completeness | canonical IDs, alias normalization, solver filtering | external ID rejected | catalog omissions cannot be repaired by the method |
| Hard obligation compilation | release/Safety/HITL/dependency constraints | infeasible/block; objective cannot override | depends on correct upstream policy representation |
| Deterministic verifier | existing authority callbacks plus full oracle | disagreement is catastrophic and persisted | verifier correctness is assumed, not proved here |
| Same verification context | hashes for policy/resource/verifier/catalog/snapshot/order | mismatch forces full fallback/rejects cache | version metadata must be faithfully supplied |

No property is classified `FORMALLY PROVED UNDER STATED ASSUMPTIONS`; there is
no machine-checked proof artifact.

