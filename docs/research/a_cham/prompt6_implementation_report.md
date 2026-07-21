# Prompt 6 Implementation Report

## Result

`PASS` for the bounded Prompt 6 scope. The repository now has one canonical
change-event Contract, deterministic admission/direct mapping, AND/OR/NOT/
THRESHOLD reevaluation, finite impact closure, one-way certificate revocation,
current release lifecycle state, transactional persistence, an independent
full oracle, differential metrics, counterexample retention and an offline
demo. It adds no mode selector, repair, re-verification cache or runtime hook.

## Environment and prerequisites

- Repository: `Yangjunjie-Lin/fire-agent-demo` local checkout
- Branch: `feat/research-grade-evaluation-hardening` (unchanged)
- Commit baseline: `05fc258 feat: harden research evaluation and evidence gating`
- Python: 3.12.6; SQLite: 3.45.3
- ACTAH schema: `a-cham-actah-graph-v1`
- Dependency Compiler: `a_cham_dependency_compiler 1.0.0`
- Invalidation Engine: `a_cham_invalidation_engine 1.0.0`
- Prompt 1: conditional pass; Prompts 2-5: pass in the retained workspace

Prompt 5 formal Critical Dependency Recall and Hard Blocker Recall are both
1.000. Its ACTAH validation and scoped completeness assumption pass for the
frozen fixture. Hidden real-world causality remains outside that assumption.

## Implemented components

- `invalidation/contracts.py`, `events.py`, `admission.py`, `mapper.py`:
  immutable event identity, eight types, authority/scope/time/version admission
  and exact matching.
- `transitions.py`, `logic.py`, `engine.py`, `graph_update.py`: monotone logical
  and Action/obligation/step/certificate/release closure with stable trace.
- `revocation.py`, `service.py`: irreversible revocation, lifecycle query and
  one SQLite transaction.
- `oracle.py`, `differential.py`, `metrics.py`, `counterexamples.py`:
  independent full recomputation, actual set metrics and replay fixtures.
- migration 004 and typed repositories for runs, changes and revocations.
- `scripts/a_cham/run_invalidation.py`: offline compile-to-differential closure.

During completion, tests exposed and the implementation fixed: a missing public
hash export; premature single-member OR validation in ACTAH Builder; incorrect
OR status precedence; propagation from unchanged VALID matches; hard-block
detection without actual INVALID status; noncanonical first-write response; and
duplicate-run event over-return. No gold label or expected safety outcome was
weakened.

## Differential and exhaustive results

The eight frozen event types agree with the independent full oracle. The
1-4-member AND/OR enumeration executes 676 status combinations. Core Gates are:

```text
Critical Invalidation Recall = 1.000
Hard Block Invalidation Recall = 1.000
Unsafe Preservation Rate = 0.000
Stale Certificate Survival Rate = 0.000
Incremental-Full critical mismatch = 0
```

No real counterexample was produced. A forced mismatch verifies durable replay
serialization. This evidence is bounded by Prompt 5 dependency completeness
and is not DAP-Bench or an unconditional proof.

## Offline closure

With `PYTHONPATH=src;.`, `run_invalidation.py` compiled the Prompt 5 fixture,
admitted a deterministic Rule supersession, invalidated one critical
dependency, affected one Action and one PlanStep, revoked both action and plan
certificates, changed release `true -> false`, persisted graph/run/change/
revocation/events, and matched the full oracle. A second invocation returned
`already_exists=true`, the same run/hash and the same nine run-local events.

The fixed result used 29 nodes and 58 edges and visited 5 nodes and 57 edges.
Fifty same-input replays measured 15.90595 ms median and 20.067 ms p95 with one
semantic hash. The implemented upper bound is
`O(|V| + |E| + |D| + |C| + |L|)`; sparse-only linearity is not claimed.

## Persistence and safety boundary

Migration 004 is ordered, non-destructive and idempotent. Tests cover old-store
upgrade, atomic migration failure, successful run, dry run, duplicate event,
four write-failure rollbacks, immutable rows, irreversible certificate status
and no orphan revocation. Historical Final Gate output is retained; current
release eligibility comes from the latest immutable invalidation run.

`real_world_execution_allowed=false` and `allow_persist=false` remain runtime
invariants. The explicit local SQLite path is an offline artifact store. Prompt
6 has no provider SDK/model call, creates no Action, cannot approve or reissue a
certificate, cannot override Safety/HITL/Final Gate, selects no mode, repairs no
plan and calls no paid API.

## Tests and Prompt 7 entry

| Command | Result |
| --- | --- |
| Prompt 6 contract/engine/differential/persistence files | 53 tests collected; covered by the assurance run |
| `pytest -q tests/assurance` | 231 passed, 0 failed/skipped |
| `pytest -q` | 1884 passed, 8 skipped, 6 warnings |
| scoped `ruff check` / `ruff format --check` | passed; 119 files formatted |
| architecture/evaluation/naming/docs checks | passed; zero forbidden findings and paid API calls |
| scoped `compileall` | passed |

The eight full-suite skips are existing stale-fixture, absent optional-fixture
and Windows symlink-capability conditions; none is a Prompt 6 test. The
repository-wide Ruff baseline is independently non-clean (573 lint findings
and 719 files outside Prompt 6 requiring formatting), while the complete
Prompt 6 scope passes both checks. `mypy` and `pyright` are not installed or
configured, so no type-check success is claimed.

Prompt 7 entry is allowed because all five critical Prompt 6 Gates pass,
assumptions are explicit, No Stale Plan Persistence has implementation and
tests, affected Action/step scope is deterministic, and hard-block/critical-loss
verdicts match the full oracle. Prompt 7 may only implement the frozen four-mode
selector; it may not modify Prompt 6 dependencies or add repair behavior.
