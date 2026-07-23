# Prompt 2 Implementation Report

## Outcome

Prompt 2 establishes a canonical, offline-only contract and persistence layer.
It does not implement ACTAH or any A-CHAM maintenance algorithm. The default
pipeline and its output are unchanged; no model API was called.

## Implemented

- Strict dataclass contracts for snapshots, deltas, state events, plan versions,
  dependencies, certificates, certificate dependencies, verification cache
  entries and assurance events.
- Deterministic UTC serialization and content hashes with injectable timestamps.
- SQLite migration ledger and idempotent migration `001_a_cham_method_enablement`.
- Compatibility extension of the existing `state_events` table without a
  duplicate event table or historical data deletion.
- Foreign keys, uniqueness constraints, indexes, immutable-history triggers and
  one-way certificate revocation.
- Typed repositories returning contracts rather than raw SQLite rows.
- Explicit adapters for current state and existing ESCP/verifier dictionaries.
- Offline plan/dependency/certificate and snapshot/delta/event round-trip tests.

## Files

| Area | Paths |
| --- | --- |
| Contracts | `src/fire_agent_demo/runtime/assurance/contracts/` |
| Adapters | `src/fire_agent_demo/runtime/assurance/adapters/` |
| Database | `src/fire_agent_demo/runtime/assurance/storage/database.py`, `migrations.py` |
| Repositories | `src/fire_agent_demo/runtime/assurance/storage/repositories.py` |
| Tests | `tests/assurance/` |

## Explicitly not implemented

There is no dependency compiler, ACTAH hypergraph, invalidation propagation,
four-mode selector, MARP solver, automatic cache reuse, selective verifier,
DAP-Bench or new planner/model. Current dependency statuses and propagation
policies are validated storage values only. A certificate with no explicit
`plan_valid` result is `INCOMPLETE` and is never release eligible.

## Compatibility and safety

The new database is opt-in and is not wired into the orchestrator. Existing
ESCP, Safety, HITL, Composer and Final Gate APIs remain unchanged. The store
enforces `real_world_execution_allowed=false`; the surrounding runtime remains
configured with `allow_persist=false`. No Agent Brain call is introduced, no
action catalog entry is created, and no release authority is bypassed. Runtime
and evaluation stores remain separate.

## Test evidence

| Command | Result |
| --- | --- |
| `pytest -q tests/assurance` | 13 passed |
| required architecture/decision/safety/output/security/pipeline set | 417 passed |
| dynamic-state and evaluation-isolation set | 309 passed, 2 existing warnings |
| `FIRE_AGENT_E2E_NETWORK_LLM_DISABLED=1 pytest -q` | 1672 passed, 8 skipped, 6 existing warnings |
| Ruff lint and formatter checks | passed |
| canonical architecture and documentation gates | all reported metrics zero |

No paid API test was invoked. The repository does not configure or install a
unified mypy/pyright command; `compileall`, strict contract tests and full pytest
provide the executable type/serialization evidence for this phase.

## Prompt 3 preconditions

Prompt 3 may consume these stable contracts through a dedicated ESCP adapter,
but it must preserve ESCP as planning authority and keep the adapter explicit.
`StateEvent` rows that predate the migration remain legacy-mapped, so temporal
semantics and dependency completeness are still provisional. Cross-time
maintenance and the four formal properties remain blocked until Prompts 4-9.
