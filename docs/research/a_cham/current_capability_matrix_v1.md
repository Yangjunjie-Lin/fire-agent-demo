# Current Capability Matrix v1

Status meanings: `IMPLEMENTED` means executable and covered for the current
single-run contract; `PARTIAL` means an implementation exists but not the
A-CHAM contract; `PROTOTYPE_ONLY` means useful research scaffolding without a
frozen guarantee; `DECLARED_ONLY` means documentation/fields without behavior;
`MISSING` means no repository capability was found.

| Capability | Current state | Code evidence | Test evidence | Directly reusable? | Missing | Later prompt |
| --- | --- | --- | --- | --- | --- | --- |
| Action-centered graph | `IMPLEMENTED` ESCP graph, ACTAH v1 and immutable invalidated snapshots | existing `action_support.py`; `runtime/assurance/graph/`; `invalidation/graph_update.py` | ESCP, ACTAH and Prompt 6/7 graph-analysis tests | Yes; online path remains unchanged | online lifecycle hook and later repair state | Prompt 8-9 |
| ACTAH temporal hypergraph | `IMPLEMENTED` representation, local validation and Prompt 6 status transition snapshots | `runtime/assurance/graph/`, `runtime/assurance/invalidation/` | all 12 nodes, 9 relations, logical/temporal/authority/cycle/invalidation tests | Yes | hidden-causality completeness and later repair/reverification | Prompt 8-10 |
| ACTAH snapshot persistence | `IMPLEMENTED` migration 002 and immutable repository | `storage/migrations.py`, `ACTAHGraphSnapshotRepository` | migration, corruption, FK, rollback, CLI round-trip tests | Yes | no online hook or update-in-place | Prompt 5/6 |
| Typed rule/evidence/state registry | `IMPLEMENTED` | `context/fusion/evidence_registry.py:build_evidence_registry`, `evidence-registry-v2` | context and ESCP tests | Yes | stable temporal schema and immutable provenance records | Prompt 2/4 |
| Action support binding | `IMPLEMENTED` rebinding plus Prompt 3 normalized mapping | `escp/action_support.py`, `assurance/adapters/dependency_adapter.py` | ESCP tests and `test_prompt3_plan_and_dependencies.py` | Yes | cross-time invalidation and completeness oracle | Prompt 5/6 |
| Proof-carrying support | `IMPLEMENTED` per-plan proof, initial certificate projection and invalidation disposition | `escp/support_paths.py`, `assurance/adapters/certificate_adapter.py`, `invalidation/engine.py` | ESCP, Prompt 3 and Prompt 6 certificate tests | Yes | certificate reissue and selective verification | Prompt 9 |
| Preconditions and dependencies | `IMPLEMENTED` deterministic structured-source compilation | existing planners/verifier plus `assurance/dependency/` | Prompt 3 tests plus Prompt 5 contract/extractor/gold tests | Yes | no hidden-causality oracle or transitive invalidation closure | Prompt 6/10 |
| Dependency Compiler | `IMPLEMENTED` for frozen structured source scope | `dependency/compiler.py`, ten `dependency/extractors/`, validation/grouping/canonical modules | `test_dependency_compiler_*`, formal 20 and fire 10 gold | Yes, canonical Prompt 6 index | cross-time affected-set propagation intentionally absent | Prompt 6 |
| Dependency completeness | `IMPLEMENTED` scoped assumption and audit report | `dependency/expectations.py`, `completeness.py`, `audit.py` | critical/blocker/gold/negative tests | Yes, with documented assumption | independent expert/domain completeness and hidden causal relations | Prompt 10 |
| Dependency compiler audit persistence | `IMPLEMENTED` immutable migration 003 store | `storage/migrations.py`, dependency compilation/candidate repositories | migration, FK, corruption, rollback, idempotency tests | Yes | no online hook by design | Prompt 6/11 |
| State freshness | `IMPLEMENTED` snapshot/read-time logic | `runtime_state/database.py:_row_to_state`, `temporal.py:with_freshness` | `tests/stages/safety/checker/test_temporal_validation.py`, dynamic-state tests | Yes | event-to-temporal-validity and invalidation trigger semantics | Prompt 6 |
| Contradiction/conflict | `IMPLEMENTED` single-run gate | `escp/plan_verifier.py`, `action_support.py`, safety conflict resolver | `test_conflict_resolution.py`, `test_confirmation_constraint_paths.py` | Yes | temporal conflict lifecycle and resolved-by evidence | Prompt 6 |
| HITL confirmation | `IMPLEMENTED` plus explicit confirmation dependency mapping | `safety/hitl/service.py`, `hitl/receipt.py`, Prompt 3 dependency adapter | HITL/release and Prompt 3 fail-closed tests | Yes | cross-plan receipt invalidation | Prompt 6 |
| Safety assurance certificate | `IMPLEMENTED` deterministic audit certificate | `safety/checker/assurance.py`, `output/final_gate/release_certificate.py` | certificate and strict schema tests | Yes, as lineage input | certificate version graph and stale-certificate revocation | Prompt 2/6 |
| Dynamic entities/latest state/events | `IMPLEMENTED` operational stores | `runtime_state/schema.py`, `database.py` tables `dynamic_entities`, `latest_states`, `state_events` | `tests/dynamic_state`, integration resource tests | Partly | unified typed `StateObservation` contract and migration/version policy | Prompt 2 |
| StateObservation | `PARTIAL` dictionary contract | `runtime_state/temporal.py:validate_observation`, `adapt_snapshot_to_observations` | temporal state tests | Yes, as seed | first-class schema, immutable identity, explicit event kind | Prompt 2 |
| StateSnapshot | `IMPLEMENTED` Prompt 2 offline contract/store | `runtime/assurance/contracts/state.py`, `adapters/existing_results.py`, `storage/repositories.py` | `tests/assurance/test_contracts.py`, closure tests | Yes, as persistence foundation | temporal semantics and invalidation triggers | Prompt 4/6 |
| StateDelta | `IMPLEMENTED` deterministic structural diff foundation | `contracts/state.py`, `adapters/existing_results.py:build_state_delta` | adapter/closure tests | Yes | automatic online delta-to-event orchestration | later integration |
| StateEvent | `IMPLEMENTED` canonical contract, legacy migration and Prompt 6 adapter | existing `state_events`, `contracts/events.py`, `invalidation/events.py` | migration, event Contract and admission tests | Yes | online event subscription | later integration |
| Snapshots persisted for A-CHAM plans | `IMPLEMENTED` explicit offline store | `storage/migrations.py`, `StateSnapshotRepository`, `PlanVersionRepository` | migration, repository and closure tests | Yes | no online persistence; future lineage semantics | Prompt 3/4 |
| Normalized runtime assurance input | `IMPLEMENTED` Prompt 3 strict Contract | `contracts/normalized.py`, `adapters/runtime_input.py` | Prompt 3 normalization tests | Yes, ACTAH builder input | automatic dependency discovery | Prompt 5 |
| Plan versions | `IMPLEMENTED` v1 persistence and v2 ESCP compiler | `contracts/plan.py`, `plan_adapter.py`, repository | Prompt 2 repository and Prompt 3 hash/lineage tests | Yes | temporal graph semantics | Prompt 4 |
| Certificate lineage | `IMPLEMENTED` initial lineage plus immutable revocation lifecycle | `certificate_adapter.py`, `invalidation/revocation.py`, migration 004 repositories | Prompt 3 and Prompt 6 transaction/revocation tests | Yes | reissue and selective verification | Prompt 9 |
| Verification cache basis | `IMPLEMENTED` identity contract/store only | `contracts/dependency.py:VerificationCacheEntry`, repository | cache-key isolation test | Yes, as schema basis | automatic reuse and equivalence oracle | Prompt 9 |
| Cross-time maintenance | `IMPLEMENTED` explicit offline invalidation and mode-decision transactions | `runtime/assurance/invalidation/service.py`, `mode_selection/service.py`, migrations 004-005 | event, propagation/mode persistence, idempotency, rollback and differential tests | Yes, offline | online subscription plus repair/reverification orchestration | Prompt 8-9 |
| Invalidation | `IMPLEMENTED` for frozen structured-source scope | `runtime/assurance/invalidation/` | eight events, 676 logical assignments, fixed scenarios, full oracle and persistence tests | Yes, Prompt 7 input | hidden-causality/expert validity and online hook | Prompt 10/11 |
| Four-mode selection | `IMPLEMENTED` for frozen Prompt 6/ACTAH scope | `runtime/assurance/mode_selection/`, migration 005 | 20 Formal + 15 FIRE_CURATED, graph algorithms, safety, determinism and persistence tests | Yes, Prompt 8 scope/constraint input | no repair execution; internal labels lack expert adjudication | Prompt 8/10/11 |
| Repair / MARP | `IMPLEMENTED` for frozen Prompt 8 offline scope: exact CP-SAT, bounded scalable solver, full gate chain and accepted lifecycle | `runtime/assurance/repair/`, schemas, migration 006, offline/evaluation scripts | MARP contract/solver/verification/persistence/gold tests; 24/24 internal cases | Yes, as Prompt 9 input after acceptance | hidden/expert gold, large-instance evidence and selective verification | Prompt 9/10/11 |
| Selective re-verification | `IMPLEMENTED` for the bounded offline Prompt 9 contract; overall `CONDITIONAL PASS` | `runtime/assurance/reverification/`: semantic diff, closure, scope, strict reuse, v2 cache, selective authority executor, independent Full Oracle, equivalence and derived issuer | Prompt 9 semantic, persistence, schema, Gold, finite-model and five-replay tests | Yes, through existing authority adapters | hidden/expert completeness, larger graph evaluation and proof-reuse target | Prompt 10/11 |
| DAP-Bench | `MISSING` | current `live_agent_capability_v2` is development protocol; no DAP schema | no DAP tests | No | temporal cases, perturbation generator, gold, splits, leakage protocol | Prompt 10 |

The matrix deliberately distinguishes single-snapshot assurance from temporal
maintenance. Existing graph fingerprints, binding rounds, stale gates, and
second verification are reusable foundations, not evidence that the four A-CHAM
properties hold beyond the documented Prompt 6 assumptions.

## Prompt 10 DAP-Bench status

`benchmarks/dap_bench/` now provides the independent v1 benchmark contract,
formal generator/oracle, replayable simulator, blind annotation workflow,
seven grouped splits, leakage audit, 11-method registry, fixed ablations,
gold-blind runner, independent evaluator, and three isolated reports. The
materialized release has 2,400 trajectories (1,200 formal, 1,080 simulation,
120 curated templates) and zero exact/hidden contamination. Curated human
double annotation remains pending, and development scope reduction is 0.175;
therefore this stage is `CONDITIONAL PASS`.
