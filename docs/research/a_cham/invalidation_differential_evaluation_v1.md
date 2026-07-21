# Invalidation Differential Evaluation v1

## Oracle separation

`run_full_assurance_reverification` rebuilds dependency statuses, logical
groups, Action/step scope, certificate dispositions, hard-block verdict and
release eligibility from the authoritative event and complete input records.
It does not call `InvalidationPropagationEngine`, consume incremental output as
a label, modify PlanVersion or issue a certificate. Its Boolean/threshold
evaluation is implemented independently from the incremental logical
evaluator. Both paths are deterministic and use no LLM/network call.

## Compared outputs

Every case compares invalid, UNKNOWN and CONFLICTED dependencies; critical and
hard-block sets; Actions; direct/downstream PlanSteps; all certificate
dispositions; release eligibility; and hard-block verdict. A full-oracle
REVOKE/RECHECK classified as incremental PRESERVE is
`unsafe_preservation`. Any such case fails the Gate and is persisted.

## Formal and curated cases

- Eight-event formal differential set: one case for every frozen event type.
- Fixed semantic scenarios: critical Rule, AND, OR one/all, NOT blocker,
  threshold unknown/failure, confirmation expiry, resource change, unrelated
  state, downstream/parallel scope, sensor conflict, incomplete completeness,
  duplicate and out-of-order events.
- Exhaustive small logic: all 676 AND/OR assignments over one to four members
  where OR has at least two members, using VALID/INVALID/UNKNOWN/CONFLICTED.
- Persistence: success, duplicate retry, dry run, four injected rollback
  checkpoints, immutable history and irreversible revocation.

## Frozen results

Run date: 2026-07-21; engine `a_cham_invalidation_engine 1.0.0`; Python 3.12.6;
SQLite 3.45.3; fixed clocks `2026-01-02T03:04:05Z` and `03:04:06Z`.

| Metric | Formal eight-event set |
| --- | ---: |
| Direct Invalidation Precision / Recall | 1.000 / 1.000 |
| Critical Invalidation Recall | 1.000 |
| Hard Block Invalidation Recall | 1.000 |
| Impact Scope Precision / Recall | 1.000 / 1.000 |
| Affected Action Precision / Recall | 1.000 / 1.000 |
| Affected PlanStep Precision / Recall | 1.000 / 1.000 |
| Certificate Revocation Precision / Recall | 1.000 / 1.000 |
| Unsafe Preservation Rate | 0.000 |
| Stale Certificate Survival Rate | 0.000 |
| Incremental-Full Agreement | 1.000 |
| Critical Verdict Mismatch | 0 |

The deterministic offline Rule case produced 29 nodes, 58 edges, 5 visited
nodes, 57 visited edges and release `true -> false`. Fifty same-input replays
measured 15.90595 ms median and 20.067 ms p95, with identical semantic hashes.
The high edge-visit ratio is reported rather than hidden; broader performance
claims require later multi-size benchmarks.

## Counterexample policy

`persist_counterexample` writes replayable JSON under
`tests/fixtures/a_cham/invalidation_counterexamples/` containing graph before
and after, PlanVersion, certificates, event, incremental/full results,
difference, engine version and config hash. The persistence format has a forced
mismatch regression test. The frozen evaluation produced zero real mismatches,
so no failure fixture exists. Counterexamples may never be deleted to make a
Gate pass; after a fix they remain permanent regression inputs.

## Limitations

The eight-event and exhaustive logical sets are formal development evidence,
not independent FIRE expert gold or DAP-Bench. Empty-applicable metric
denominators use the documented convention 1.0 and must be reported as N/A in
later benchmark tables. The current full oracle is independent from the
incremental engine but remains repository-local code, not an external theorem
prover.
