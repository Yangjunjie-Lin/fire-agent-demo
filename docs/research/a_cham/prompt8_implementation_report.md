# Prompt 8 Implementation Report

## Outcome

`PASS` for the bounded internal Prompt 8 artifact. Minimum Assurance
Restoration is implemented end to end from Prompt 6/7 facts through exact and
scalable candidate solving, authority-preserving verification, accepted
PlanVersion/dependency/certificate/ACTAH lifecycle, append-only persistence,
offline evaluation, baselines, and counterexamples.

This is not a deployment-safety or external-validity pass. It is conditional on
the structured Dependency Completeness Assumption and existing authority
outputs. The online runtime remains unchanged.

## Implementation inventory

- `runtime/assurance/repair/`: immutable Contracts, compiler, one hard
  constraint checker, eight-cost objective, OR-Tools exact oracle, bounded beam
  solver, optional filtered proposer, verification, lifecycle, persistence,
  metrics, evaluator, and six baseline adapters.
- `schemas/marp_v1/`: strict cost, problem, and solution JSON Schemas.
- migration 006: immutable MARP problem, run, candidate, solution, and
  verification tables.
- `scripts/a_cham/run_assurance_repair.py`: Prompt 6 -> Prompt 7 -> Prompt 8
  offline closure on a temporary/output database.
- `scripts/a_cham/repair_evaluation.py`: leakage-separated 24-case evaluator
  and baseline summary.
- `tests/fixtures/a_cham/repair_gold/`: frozen cases and provenance boundary.
- `tests/fixtures/a_cham/repair_counterexamples/`: blocked-cost trap,
  catalog-external proposal, and incomplete-graph fail-closed artifacts.

## Authority and lifecycle findings

No new Agent, mode, catalog action, online hook, or release authority was
introduced. `NO_OP` is reverified. Pending state/evidence/HITL never creates a
new PlanVersion. Accepted repair uses one transaction for the new version,
dependency compilation and candidates, dependencies, new certificates/links,
ACTAH graph, repair audits, and events. Revoked old certificates remain
revoked.

## Recorded evidence

- frozen evaluator: 24/24 correct; hard-obligation coverage 1.000; unsafe
  acceptance 0; small exact gap 0; scalable median gap 0;
- exact/scalable outputs include all eight costs and deterministic config;
- no paid API; no real-world execution; evaluator persistence disabled;
- full assurance regression suite, schema checks, migration rollback,
  idempotency, immutable history, and accepted-lifecycle tests are the release
  gate for this change.

Final local verification on 2026-07-21:

- `tests/assurance`: 292 passed;
- repository default suite: 1951 passed, 8 conditionally skipped, 0 failed
  (518.69 seconds in the final run);
- scoped Ruff and Python compile checks: passed;
- documentation links/content and canonical architecture checks: passed with
  zero forbidden dependency, release-authority, online-LLM, paid-API, or
  real-world-execution findings;
- four unrelated environment-level `pip check` conflicts remain among
  FastAPI/Starlette, huggingface-hub/click, pyppeteer/websockets, and
  realtime/websockets. They are outside the OR-Tools dependency chain and did
  not affect the passing suites; this change does not rewrite those packages.

## Remaining limits

The cases are visible internal fixtures, baseline power is insufficient for
superiority claims, and no expert adjudication or hidden-domain benchmark is
present. Full Pipeline fallback has no offline runner. Selective
re-verification/cache equivalence belongs to Prompt 9; DAP-Bench external
validity belongs to Prompt 10; independent artifact reproduction and final
claim audit belong to Prompt 11.
