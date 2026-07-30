# Incremental-Full Equivalence v1

## Statement and assumptions

For an old/new bundle whose semantic diff and dependency closure are complete,
all reused fragments satisfy the strict policy, all reverified authority calls
use the existing deterministic authorities, and the Full Oracle evaluates the
entire target bundle independently, a released incremental result must match
the Full Oracle on every critical action, obligation, dependency, Safety, HITL,
Final Gate, release and certificate-validity verdict. A more conservative
incremental result is reported, never upgraded to pass.

This is a bounded conditional statement, not a machine-checked theorem. It
does not cover hidden dependencies or expert/external validity outside Prompt
5-8 assumptions.

## Mapping and comparison

`SelectiveReverificationExecutor` creates the incremental result;
`FullVerificationOracle` calls `ExistingAuthorityAdapter.verify_full` directly
without cache/incremental input; `IncrementalFullEquivalenceChecker` compares
action, obligation, dependency, certificate, Safety, HITL, Final Gate and
release maps. Unsafe acceptance and any critical mismatch are explicit result
fields and are persisted.

## Mismatch policy

Any unsafe acceptance is catastrophic for the evaluation gate. The run remains
in immutable history, no derived certificate is issued, and the case is added
to the permanent counterexample corpus. Full fallback is recorded separately
and is not counted as selective success.

## Evidence and limits

The Prompt 9 semantic/persistence tests, 30-case Gold metadata corpus,
61,440-case finite safety model and five-replay offline closure report critical
agreement 1.0 with zero unsafe acceptance. The concrete fixture uses a
recorded authority adapter; production integration still requires deployment
of the existing authority callbacks and hidden-domain evaluation.
