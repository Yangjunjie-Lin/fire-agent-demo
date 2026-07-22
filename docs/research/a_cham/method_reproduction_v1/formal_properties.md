# Formal Properties and Executable Invariants

## Sound invalidation

For direct match set `I_0`, propagation returns the least fixed point `I* = μX[I_0 ∪ Propagate(X,G_t)]` under the frozen monotone status transition and logical semantics. The implementation provides a proof sketch plus finite and differential testing; it is not a machine-checked universal proof.

## No stale plan persistence

`CriticalAssuranceLost(π_t) ⇒ release_eligible=false`. The engine checks this after event handling, invalidation, mode selection, before repair, after repair, after re-verification, and before Final Gate publication.

## Repair soundness

`Accepted(π') ⇒ HardObligations(π') ∧ ESCP(π') ∧ Safety(π') ∧ HITL(π') ∧ FinalGate(π')`. The implication is enforced by the candidate verification pipeline and checked again by the orchestrator.

## Incremental/full equivalence

For the same new context, the incremental and full verdict vectors must be equal. A mismatch blocks certificate issuance and current-plan publication. Differential tests include an intentionally omitted dependency verdict and an unsafe over-acceptance mutation.
