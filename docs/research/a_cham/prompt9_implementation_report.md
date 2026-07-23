# Prompt 9 Implementation Report

## Decision

`CONDITIONAL PASS`. The implementation is complete for the frozen offline
Prompt 8 contract and its safety gates pass. Scope reduction is 50%, but
latency reduction ratio is -727.974 and proof/certificate reuse is 33.3%, both missing
their internal targets. Prompt 10 is blocked by the research plan until a
broader evaluation or justified optimization is performed. No safety condition
was relaxed.

## Prompt 8 prerequisites

Prompt 8 recorded accepted hard-obligation coverage 1.000, unsafe repair
acceptance 0, blocked/forbidden violations 0, exact small-instance gap 0 and
preserved PlanVersion/ACTAH/certificate lineage. The existing authority chain
and dependency completeness assumption remain explicit preconditions.

## Implementation inventory

- `runtime/assurance/reverification/`: one canonical diff, closure, scope,
  reuse policy, cache, executor, oracle, equivalence, issuer and persistence
  package.
- `schemas/reverification_v1/`: semantic diff, scope, decision, cache,
  incremental, full, equivalence and run schemas.
- migration 007: v2 semantic cache fields and immutable re-verification audit
  tables in the existing assurance store.
- `scripts/a_cham/run_selective_reverification.py`: offline five-replay paired
  closure and baseline report.
- frozen 30-case Gold and eight-case counterexample corpora.

## Behavior

Semantic diff matches semantic projections; ACTAH forward closure and
fail-closed scope decide affected objects. Reuse evaluates 22 conditions. Raw
cache hits are not authority. Selective execution preserves ESCP -> Safety ->
HITL -> Final Gate order, then the independent full oracle compares every
critical verdict. New PlanVersions receive new derived certificate IDs and
immutable lineage; same-PlanVersion preservation remains distinct.

## Evidence

The 61,440-case finite model has critical agreement 1.000 and zero unsafe
acceptance/mismatch. Five paired fixture replays have the same safety result;
scope reduction is 50%, latency reduction ratio -727.974, reuse 33.3%. Persistence,
rollback, duplicate identity, schema, baseline isolation and Prompt 1-8
regression tests are included. These are bounded offline results, not external
validity or a machine-checked theorem.

## Prompt 10 boundary

Before Prompt 10, repeat the evaluation on hidden/larger assurance bundles,
raise or explain proof reuse without weakening policy, and retain all
counterexamples. DAP-Bench, expert labels and deployment integration are
deferred; no online runtime or new verifier is introduced here.
