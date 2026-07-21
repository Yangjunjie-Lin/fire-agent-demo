# A-CHAM Contract Catalog v1

Records below are dataclass contracts in
`src/fire_agent_demo/runtime/assurance/contracts/`, with Prompt 5 compiler
contracts under `dependency/contracts.py`, Prompt 6 lifecycle contracts under
`invalidation/contracts.py` and Prompt 7 analyses/decision under
`mode_selection/contracts.py`. They have deterministic serialization,
explicit UTC/schema validation and no model/database client.

| Contract | Purpose | Authority owner | Created by | Consumed by | Mutable fields | Immutable fields | Persistence table | Schema version | Future Prompt owner |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `StateSnapshot` | point-in-time state record | context/state source | explicit state adapter | delta builder, later ACTAH | none | all record fields | `state_snapshots` | `a-cham-state-snapshot-v1` | 4/6 |
| `StateDelta` | structural diff between snapshots | deterministic adapter | delta adapter | later invalidation input | none | all record fields | `state_deltas` | `a-cham-state-delta-v1` | 6 |
| `StateEvent` | normalized state event | existing state source | state repository/adapter | snapshot audit and later invalidation | none | append-only fields | existing `state_events` | `a-cham-state-event-v1` | 6 |
| `NormalizedAssuranceRuntimeResult` | strict existing-runtime projection | source authorities retained per field | Prompt 3 normalizer | plan/dependency/certificate compilers | none | all fields | not persisted separately | `a-cham-normalized-runtime-result-v1` | 4 |
| `DependencyCompilationReport` | explicit mapping completeness | assurance adapter audit layer | Prompt 3 dependency compiler | certificates and lifecycle events | none | all fields | `assurance_events` payload | `a-cham-dependency-compilation-report-v1` | 5 |
| `PlanVersion` | immutable existing-plan lineage | ESCP plan authority | ESCP adapter | dependencies and certificate adapter | none | all version fields | `plan_versions` | v1 legacy / `a-cham-plan-version-v2` Prompt 3 | 4 |
| `PlanDependency` | explicit support/precondition relation | ESCP/state/rule source | explicit-field adapter | certificate binding, later compiler | status stored only; no algorithmic mutation | issuance record | `plan_dependencies` | `a-cham-plan-dependency-v1` | 5/6 |
| `AssuranceCertificate` | deterministic verification record | Safety Assurance Engine | deterministic adapter | later release/invalidation audits | one-way revocation fields | issuance fields and hash | `assurance_certificates` | `a-cham-assurance-certificate-v1` | 6/9 |
| `CertificateDependency` | issue-time certificate support binding | certificate repository | binding adapter | later stale-certificate checks | none | all fields | `certificate_dependencies` | `a-cham-certificate-dependency-v1` | 6/9 |
| `VerificationCacheEntry` | versioned cache basis | deterministic verifier | explicit persistence caller | Prompt 9 cache algorithm | none in Prompt 2 | all fields | `verification_cache_entries` | `a-cham-verification-cache-v1` | 9 |
| `AssuranceEvent` | internal lifecycle audit event | persistence/audit layer | explicit repository caller | artifact audit | none | all fields | `assurance_events` | `a-cham-assurance-event-v1` | 6/11 |
| `AssuranceChangeEvent` | canonical admitted change input for eight frozen types | state/rule/evidence/HITL/resource/Safety authority retained | deterministic event builder or StateEvent adapter | admission, mapper, incremental/full paths | none | scope, subject, versions, time, authority, event hash | nested `invalidation_runs` event JSON | `a-cham-assurance-change-event-v1` | 6/7/11 |
| `EventAdmissionResult` | authority/scope/time/version/duplicate verdict | deterministic admission service | `EventAdmissionService` | invalidation engine/audit | none | verdict, matched nodes, reason codes | nested run result | `a-cham-event-admission-v1` | 6/11 |
| `DirectInvalidationResult` | exact event-to-dependency/node/edge matches | deterministic mapper | `DirectInvalidationMapper` | propagation and evaluation | none | status map, critical/blocker/ambiguity sets | nested run result | `a-cham-direct-invalidation-v1` | 6/7/11 |
| `InvalidationPropagationResult` | complete affected/preservable closure and release transition | deterministic A-CHAM service; no approval authority | canonical propagation engine | persistence, Prompt 7, differential evaluator | none | all semantic output; latency excluded from hash | `invalidation_runs.result_payload_json` | `a-cham-invalidation-result-v1` | 6/7/11 |
| `InvalidationRunRecord` | immutable propagation identity and artifact manifest | local research persistence | `InvalidationService` | lifecycle query/artifact audit | none | event/graph/compiler/engine/config/release/hash fields | `invalidation_runs` | `a-cham-invalidation-run-v1` | 6/11 |
| `InvalidationObjectChangeRecord` | immutable causal status-change audit | deterministic propagation | `InvalidationService` | trace/replay audit | none | object transition, reason, parent causes | `invalidation_object_changes` | `a-cham-invalidation-object-change-v1` | 6/11 |
| `CertificateRevocationRecord` | irreversible certificate-event binding | deterministic revocation authority | `InvalidationService` | lifecycle/artifact audit | none | run, certificate, event, reasons and UTC revocation | `certificate_revocations` | `a-cham-certificate-revocation-v1` | 6/9/11 |
| `ACTAHProvenance` | typed source lineage for graph objects | originating Contract authority retained | Prompt 4 adapters | validator/fingerprint | none | all fields | nested graph payload | `a-cham-actah-provenance-v1` | 5/11 |
| `ACTAHNode` | one of twelve assurance objects | originating ESCP/Safety/HITL/Final/state/rule/evidence authority | ACTAH builder | validator/queries | none | all fields | nested graph payload | `a-cham-actah-node-v1` | 5/6 |
| `ACTAHHyperedge` | typed n-ary relation and logical group | source relation authority retained | ACTAH builder | validator/queries | none | all fields | nested graph payload | `a-cham-actah-hyperedge-v1` | 5/6 |
| `ACTAHGraph` | immutable temporal assurance hypergraph snapshot | representation only; no approval authority | ACTAH builder | Prompt 5+ and artifact audit | none | all fields | `actah_graph_snapshots` | `a-cham-actah-graph-v1` | 5/6/11 |
| `DependencyCandidate` | auditable extracted/normalized/validated relation candidate | originating source retained; compiler has no approval authority | one of ten deterministic extractors | validator, canonical compiler, audit repository | lifecycle only before persistence | semantic identity/source lineage after creation | `dependency_candidates` payload | `a-cham-dependency-candidate-v1` | 5/6 |
| `DependencySourceBundle` | versioned immutable compiler input projection | existing catalog/rule/evidence/state/HITL/release authorities | source-bundle adapter | extractors and compilation identity | none | all source records and bundle hash | nested audit identity | `a-cham-dependency-source-bundle-v1` | 5/6 |
| `DependencyExpectation` | independently enumerable dependency obligation | schema/catalog/release source authority | expected-set builder or human gold loader | completeness and metrics only | none | semantic key and critical/blocker labels | not persisted as production authority | `a-cham-dependency-expectation-v1` | 5/10 |
| `LogicalGroupRecord` | explicit group identity and validation result | source logical structure retained | group compiler | PlanDependency/ACTAH adapter and audit | none | operator, members, scope, threshold | nested compilation audit | `a-cham-dependency-logical-group-v1` | 5/6 |
| `DependencyCompletenessReport` | scoped expected-vs-compiled coverage and assumption | deterministic audit layer only | completeness evaluator | certificate fail-closed input and Prompt 6 entry | none | counts, missing IDs, statuses and report hash | `dependency_compilation_runs` JSON | `a-cham-dependency-completeness-v1` | 5/6/10 |
| `DependencyCompilationAuditManifest` | reproducible extractor/config/result manifest | deterministic audit layer only | compiler | artifact audit/evaluation | none | versions, counts, hashes, errors | `dependency_compilation_runs` JSON | `a-cham-dependency-audit-manifest-v1` | 5/11 |
| `DependencyCompilationRecord` | immutable persisted compilation identity | local research persistence service | dependency service | repositories/read-back | none | plan/snapshot/config/source/compilation identity | `dependency_compilation_runs` | `a-cham-dependency-compilation-record-v1` | 5/6/11 |
| `AssuranceCutAnalysis` | minimal target cut sets and invalidated/partial classification | deterministic representation analysis only | `AssuranceCutAnalyzer` | selector, evaluation, trace | none | targets, paths/cuts, completeness, method and hash | nested `mode_selection_runs` payload | Prompt 7 typed v1 | 7/8/11 |
| `AssuranceDominatorAnalysis` | guarantee-path dominator classification | deterministic representation analysis only | `AssuranceDominatorAnalyzer` | selector, evaluation, trace | none | targets, dominators, completeness and hash | nested `mode_selection_runs` payload | Prompt 7 typed v1 | 7/8/11 |
| `LocalRepairFeasibility` | bounded possibility and preserved scope without solving repair | deterministic analysis only | feasibility analyzer | selector and Prompt 8 input | none | status, segment/candidate/constraint facts and hash | nested run and decision payload | Prompt 7 typed v1 | 7/8/11 |
| `HardInvariantAnalysis` | current/frontier fail-closed safety facts | existing Safety/HITL/Final/plan authority retained | hard-invariant analyzer | selector | none | violations, at-risk Actions, immediate verdict and hash | nested `mode_selection_runs` payload | Prompt 7 typed v1 | 7/11 |
| `AssuranceModeDecision` | unique four-mode processing-scope instruction | deterministic selector; no execution/release authority | `AssuranceModeSelector` | Prompt 8 scope, evaluation and artifact audit | none | mode/status, causes, analyses, trace, versions and decision hash | `mode_decisions` | `a-cham-assurance-mode-decision-v1` | 7/8/11 |
| `ModeSelectionRunRecord` | immutable analysis transaction identity and payload | local research persistence | `ModeSelectionService` | repositories/artifact audit | none | propagation/graph/selector/config identity and all analysis hashes | `mode_selection_runs` | `a-cham-mode-selection-run-v1` | 7/11 |
| `MARPCostConfig` | frozen eight-component integer objective and semantic hash | research configuration only | MARP compiler/solvers | exact/scalable evaluation | none | every coefficient and config hash | nested problem/run payload | `a-cham-marp-cost-config-v1` | 8/11 |
| `MARPCandidateAction` | catalog-bound action and explicit pending assurance work | Action Catalog and existing fact authorities retained | MARP problem compiler | exact/scalable solvers | none | applicability, preconditions, dependencies, acquisition/refresh/HITL/risk costs | nested `marp_problems` payload | Prompt 8 typed v1 | 8/9 |
| `MARPHardConstraint` | auditable hard fact with source, authority and scope | originating ESCP/Safety/HITL/state/resource authority retained | `MARPConstraintCompiler` | both solvers and verification | none | type, authority, related IDs, reason and parameters | nested problem/solution audit | Prompt 8 typed v1 | 8/9/11 |
| `MARPProblem` | immutable restoration problem bound to Prompt 6/7 lineage | deterministic compiler; no release authority | `MARPProblemCompiler` | exact/scalable solvers and audit | none | all plan/event/graph/compiler/scope/catalog/cost facts | `marp_problems` | `a-cham-marp-v1` | 8/9/11 |
| `MARPSolution` | candidate/edit/pending/cost/solver result | solver proposal only | exact or scalable MARP solver | verification and audit | none | all semantic fields; latency excluded from hash | `repair_solutions` | `a-cham-marp-solution-v1` | 8/9/11 |
| `AssuranceRepairResult` | authority-gated repair outcome and new-lineage reference | existing ESCP/Safety/HITL/Final Gate retained | `MARPRepairService` | lifecycle/audit and Prompt 9 | none | statuses, selected hashes, gate results, fallback and lineage | `repair_runs` payload | `a-cham-assurance-repair-result-v1` | 8/9/11 |

No contract contains a database connection or model client. `metadata` is
non-authoritative auxiliary information; authority fields are explicit and
validated. Agent Brain is rejected as a certificate issuer, and every plan and
certificate and invalidation result enforces
`real_world_execution_allowed=false`.

## Prompt 9 contracts

| Contract | Purpose | Authority owner | Persistence | Schema |
| --- | --- | --- | --- | --- |
| `AssuranceBundle` | immutable old/new selective-verification input | existing Prompt 1-8 authorities | run payload | `a-cham-assurance-bundle-v1` |
| `AssuranceSemanticDiff` | semantic change classification and hash | deterministic diff layer | `semantic_diffs` | `a-cham-assurance-semantic-diff-v1` |
| `VerificationDependencyClosure` | ACTAH forward impact closure | deterministic graph layer | run payload | `a-cham-verification-dependency-closure-v1` |
| `ReverificationScope` | disjoint reuse/reverify/full scope and stage flags | deterministic scope layer | `reverification_scopes` | `a-cham-reverification-scope-v1` |
| `CertificateReuseDecision` | 22-condition proof/certificate decision | deterministic policy layer | `certificate_reuse_decisions` | `a-cham-certificate-reuse-decision-v1` |
| `VerificationCacheKey` / `CacheLookupResult` | semantic cache identity and audit | cache optimization layer | `verification_cache_decisions` plus existing cache | `a-cham-semantic-cache-key-v1` |
| `IncrementalVerificationResult` / `FullVerificationResult` | stage-preserving result records | existing verifier authorities | result tables/run payload | `a-cham-incremental-verification-result-v1`, `a-cham-full-verification-result-v1` |
| `EquivalenceResult` | independent incremental/full comparison | deterministic comparison layer | `equivalence_results` | `a-cham-incremental-full-equivalence-v1` |
| `ReverificationRunRecord` | immutable paired evaluation identity | offline assurance store | `reverification_runs` | `a-cham-reverification-run-v1` |

Prompt 9 contracts contain no model client, online hook or release authority.

## Prompt 10 benchmark contracts

| Contract | Purpose | Authority | Schema |
| --- | --- | --- | --- |
| `DAPBenchInstance` | canonical trajectory/input/gold/provenance record | benchmark evaluator only | `dap-bench-instance-v1` |
| `DAPBenchPrediction` | method output with no gold fields | method adapter | `dap-bench-prediction-v1` |
| `DAPBenchResult` | post-hoc plane-specific metrics | independent evaluator | `dap-bench-result-v1` |
| `Provenance` / `Event` | source/checksum and ordered dynamic event | generator/simulator | `dap-bench-provenance-v1` |

The runner is structurally unable to receive `gold_*` fields; DeepEval/external
quality records do not issue certificates or alter any result.
