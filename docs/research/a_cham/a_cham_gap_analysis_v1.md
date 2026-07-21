# A-CHAM Gap Analysis v1

This is a prompt-by-prompt entry contract. No row authorizes implementation in
this audit.

| Prompt | Current foundation | Missing capability | Required inputs | Required outputs | Dependency | Risk | Acceptance gate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2 Schema / DB | Prompt 2 now provides versioned contracts, explicit SQLite migration, legacy `state_events` compatibility, repositories and offline adapters; normal runtime remains `allow_persist=false` | temporal semantics, complete dependency compilation, online read-only proof and stale-certificate behavior remain open | existing registry/state/plan/certificate fields | versioned schema set, migration manifest, repository interfaces and two minimal round-trip closures | Prompt 1 audit plus explicit offline store | hidden persistence, identity collisions, provisional dependency mapping | contract/migration/repository/closure tests pass; no runtime wiring |
| 3 ESCP Adapter | Prompt 3 now provides strict normalization, catalog/order validation, v2 PlanVersion, eight explicit dependency mappings, initial action/plan certificates and transactional service | temporal graph identity and automatic/transitive dependency completeness remain absent | Prompt 2 records and current ESCP/Safety/HITL/Final outputs | normalized Contract, compilation report, certificates, links and lifecycle events | Prompt 2 | false completeness and duplicate authority, mitigated by explicit-only/fail-closed tests | catalog/proof preservation, deny monotonicity, rollback and idempotency tests pass |
| 4 ACTAH | Prompt 4 now provides 12-node/9-relation temporal hypergraph Contracts, explicit adapters, deterministic validator/fingerprint, structural queries and immutable snapshots | no automatic dependency discovery or cross-time propagation by design | Prompt 3 plans/dependencies/certificates, snapshots/events | ACTAH graph snapshot and validation report | Prompt 2 and Prompt 3 | graph duplication mitigated by adapters and strict separate ownership | representation, semantic cases, persistence and determinism gates pass |
| 5 Dependency Compiler | `IMPLEMENTED`: ten deterministic extractors, strict candidates, typed validation/groups, canonical dependencies, scoped completeness, migration 003 and gold evaluator | hidden causal dependencies outside structured sources remain a data/benchmark limitation; no propagation by design | Prompt 3 normalized bundle and Prompt 4 ACTAH vocabulary | stable dependency index, audit manifest and completeness assumption | Prompt 4 complete | false negatives mitigated by formal/fire gold and fail-closed critical coverage | formal Critical Recall 100%, Hard Blocker Recall 100%, logical accuracy 100%; fire targets pass |
| 6 Invalidation | `IMPLEMENTED`: eight-event admission, exact mapping, logical/worklist closure, revocation, migration 004, full oracle and offline demo | online event subscription and hidden-world dependency completeness remain outside scope | Prompt 5 dependencies/ACTAH, change event, plan/certificates | deterministic affected/preservable scope, revoked certificates and release lifecycle | Prompt 5 passed | unsafe preservation mitigated by independent differential tests and fail-closed completeness | Critical/Hard Recall 100%, unsafe/stale survival 0, critical mismatch 0 |
| 7 Mode Selector | `IMPLEMENTED`: one deterministic four-mode selector, cuts, dominators, segments, assumptions, alternatives, feasibility, invariants, migration 005 and evaluation | no online hook or mode execution by design; FIRE gold remains internal | Prompt 6 result, ACTAH, PlanVersion, obligations, alternatives and completeness | immutable mode, trace, reasons, scope/constraint facts and baseline evidence | Prompt 6 passed | unsafe NO_OP/local or graph-direction error mitigated by fail-closed and gold/counterexample tests | Formal/Fire safety gates 100%, Macro-F1 1.000, catastrophic 0 |
| 8 MARP | `IMPLEMENTED`: versioned problem/cost/solution Contracts, one constraint compiler, exact CP-SAT, bounded scalable solver, existing authority gates, lifecycle/persistence and 24-case evaluator | large-instance/expert/hidden-set validation and selective re-verification remain later work | invalidated plan, Prompt 7 scope/obligations, candidate catalog and current assurance facts | accepted new lineage, explicit pending/failure, or safe block | Prompt 7 passed | unsafe acceptance mitigated by fail-closed gates; visible gold limits external validity | internal Hard Obligation Coverage 1.000, Unsafe Acceptance 0, exact and scalable median gap 0 |
| 9 Selective Re-verification | `CONDITIONAL PASS`: semantic diff, ACTAH closure, strict reuse, v2 cache, selective authority chain, derived certificates, independent Full Oracle and equivalence are implemented offline | hidden/expert dependency validity, larger graphs and 40% proof-reuse target remain open | accepted repaired PlanVersion, dependencies, ACTAH, certificates and existing authority callbacks | diff, closure, scope, decisions/cache audit, incremental/full/equivalence results, lineage, metrics and immutable run | Prompt 8 | stale cache or missed dependency | critical agreement 1.000; unsafe/stale/invalid-cache/revoked rates 0; conditional efficiency evidence |
| 10 DAP-Bench | v2 capability benchmark, split manifests, leakage checks, frozen bundle validators | temporal dynamic assurance cases and three frozen domains | snapshots/deltas/events, oracle outcomes, perturbation seeds | DAP-Bench schema, splits, gold, manifest | Prompts 2-9 | self-confirming benchmark and gold leakage | Benchmark Agreement, leakage, reproducibility |
| 11 Final Audit | architecture and evaluation gates already exist | A-CHAM artifact audit, formal-property evidence, paper claims matrix | all prior artifacts and logs | frozen result manifest and claim/evidence report | all previous prompts | method-architecture duplication, theory mismatch | all acceptance gates and artifact reproduction |

## Prompt 10 result

The entry condition is now exercised by DAP-Bench v1. Formal and simulation
records are method-independent and replayable; gold is isolated from runner
inputs; the seven-way split/leakage audit reports exact duplicate and hidden
contamination zero. The remaining blockers are pending independent expert
double annotation for 120 curated templates and selective scope reduction
below the 0.40 internal target. No Prompt 5-9 method logic was redesigned.

## Explicit blocker policy

The direct shared LLM transport caller gap from
`authority_boundary_audit_v1.md` is a `BLOCKER_FOR_LATER_PROMPT` for any change
that broadens model access. It is not fixed here because the user forbade
runtime behavior changes. Prompt 2 may add only schema/database contracts and
must not silently repair unrelated transport behavior.

## Prompt 9 result

The bounded offline implementation is `CONDITIONAL PASS`: all recorded safety
gates are zero-failure, while proof/certificate reuse is 0.333 on the two-action
fixture and below the 0.40 efficiency target. Hidden-domain evaluation remains
an explicit Prompt 10 entry condition.
