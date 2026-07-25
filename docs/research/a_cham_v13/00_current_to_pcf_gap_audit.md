# Current A-CHAM to PCF Gap Audit

Baseline: `develop` at `cca22796133bc01a131492ab2cd61a83240a1e4f`. The initial worktree was clean and `origin/develop...HEAD` was `0 0` after fetching the remote reference.

This audit treats ACTAH as the current source substrate. It does not relabel an ACTAH snapshot as a full history or a PCF.

## Audited scope inventory

All paths requested for Batch 1 were enumerated and inspected at the baseline commit. Counts below are repository files, not generated caches.

| Requested path | Files | Representative evidence | v13 disposition |
|---|---:|---|---|
| `runtime/assurance/a_cham/` | 5 | `engine.py:AChamEngine`, `contracts.py:AChamTransitionResult`, `certificate_authority.py` | Compatibility orchestration and current administrative certificate lifecycle. |
| `runtime/assurance/contracts/` | 8 | `state.py:StateSnapshot`, `plan.py:PlanVersion`, `dependency.py:PlanDependency`, `certificate.py:AssuranceCertificate` | Reusable source records; not a full certification history aggregate. |
| `runtime/assurance/graph/` | 20 | `builder.py:ACTAHBuilder`, `graph.py:ACTAHGraph`, `fingerprint.py:compute_actah_fingerprint`, `validator.py` | Reusable typed ACTAH substrate; not a PCF or proof-DAG compiler. |
| `runtime/assurance/invalidation/` | 17 | `engine.py`, `contracts.py:InvalidationPropagationResult`, `transitions.py` | Existing deterministic current-graph invalidation; unchanged by shadow mode. |
| `runtime/assurance/mode_selection/` | 21 | `pipeline.py`, `selector.py`, `projection.py`, `invariants.py` | Existing business decision path; not a continuation policy. |
| `runtime/assurance/repair/` | 24 | `problem.py:MARPProblemCompiler`, `service.py:MARPRepairService`, `objective.py`, `persistence.py` | One-shot repair compatibility layer; not minimax PCF semantics. |
| `runtime/assurance/reverification/` | 25 | `reuse_policy.py`, `equivalence.py:IncrementalFullEquivalenceChecker`, `service.py`, `persistence.py` | Current-context selective reverification; not future release-context equivalence. |
| `tests/assurance/` | 69 | ACTAH, invalidation, mode-selection, MARP, A-CHAM and reverification tests including frozen Gold tests | Regression oracle and source-semantic evidence; not theorem evidence. |
| `tests/component_assurance/` | 3 | `agent_brain/test_unknown_field_rejection.py` | Strict-boundary regression coverage; no PCF semantics. |
| `tests/dap_bench/` | 2 | `test_dap_bench.py` | Case-study/benchmark governance coverage; no PCF theorem evidence. |
| `artifacts/a_cham/` | 4 | `reverification_report.json` and three versioned reverification reports | Frozen legacy empirical evidence; not modified and not v13 main-contribution evidence. |
| `.github/workflows/` | 11 | `python-tests.yml`, `dap-bench.yml`, assurance/evaluation workflows | Existing CI constraints reviewed; Batch 1 adds an isolated offline PCF workflow. |

| # | Question | Finding and bound evidence |
|---|---|---|
| 1 | Full ACTAH source semantics | `StateSnapshot` (`contracts/state.py:36`), `PlanVersion` (`contracts/plan.py:102`), `PlanDependency` (`contracts/dependency.py:97`), `AssuranceCertificate` (`contracts/certificate.py:42`), typed ACTAH nodes/hyperedges, invalidation results, mode decisions, MARP runs and reverification results are reusable source records. Tests: `test_actah_contracts.py`, `test_invalidation_engine.py`, `test_mode_selection_contracts_and_pipeline.py`, `test_reverification_semantics.py`. They are components of source semantics, not one full-history object. |
| 2 | Snapshot-only structures | `ACTAHBuilder` says it compiles “one immutable ACTAH snapshot” (`graph/builder.py:511-512`); `ACTAHGraph.snapshot_id` is explicit (`graph/graph.py:107-113`). `StateSnapshot`, a `PlanVersion`, certificate status at a time, and `AChamTransitionResult.graph_before/after` are snapshots or transition-local records. Tests: `test_actah_persistence.py:17`, `test_contracts.py:14`. |
| 3 | Residual plan | Partial only. `PlanVersion.plan_steps` plus `completed_step_ids` (`contracts/plan.py:112-113`) and invalidation `future_plan_step_ids` (`invalidation/contracts.py:338`) permit reconstruction of a residual prefix/suffix, but there is no contract carrying remaining steps, still-relevant executed summaries, causal support assignments, and open typed obligations together. |
| 4 | Supporter identity | Partial. ACTAH hyperedges preserve `source_node_ids` and `source_record_ids` (`graph/hyperedge.py:54-71`), and the builder records action/step support. There is no explicit per-obligation `SupporterAssignment` lifecycle. Tests: `test_actah_semantic_cases.py` and `test_actah_fingerprint_queries.py:99`. |
| 5 | Evidence source identity | Partial and reusable. Evidence nodes preserve `canonical_source_id`; graph fingerprints retain it (`graph/fingerprint.py:32`) and hyperedges preserve source records (`graph/fingerprint.py:91`). This is not uniformly separated from source version/provenance identity. Tests: `test_actah_builder_validator.py:90`. |
| 6 | Authority identity | Partial. Certificates retain `issued_by` (`contracts/certificate.py:51`) while graph nodes/edges mostly retain an authority *level* (`graph/node.py`, `graph/hyperedge.py:64`), which is not always an authority-instance identity. Tests reject agent authority (`test_actah_builder_validator.py:281`, `test_prompt3_certificates_and_service.py:91`). |
| 7 | HITL approval identity | Partial. `HUMAN_CONFIRMATION` nodes and confirmation dependency source IDs preserve a confirmation identifier; runtime fixtures use `confirmation_id` (`tests/assurance/prompt3_fixtures.py:192`). A stable approval/receipt identity is not mandatory in every certificate or transition. |
| 8 | Release episode identity | Absent in the pre-v13 assurance packages. Release status, release obligations and Final Gate records exist, but there is no `release_episode_id`/parent episode contract spanning dispatch and handoff. |
| 9 | Typed proof-field lifecycle | Absent. `CertificateLifecycleStatus` (`a_cham/contracts.py:28`) describes certificate administration (`ACTIVE`, `REVOKED`, and similar), not mutable/bound/consumed/discharged proof fields. Dependency-candidate lifecycle tests do not provide commitment lifecycle semantics. |
| 10 | Audit log versus online state | Separation exists in persistence modules (`repair/persistence.py:1`, `reverification/persistence.py:1`), but `AChamTransitionResult` embeds a transition trace (`a_cham/contracts.py:53,154`) inside its result serialization/hash. There was no compact audit reference contract for a future online state. This is a representation gap, not a claim that the repository stores every audit row in ACTAH. |
| 11 | MARP one-shot repair | Yes. `MARPProblemCompiler.compile` creates one problem from a selected mode/event and `MARPRepairService.repair` (`repair/service.py:76,96`) returns a candidate/accepted repair. There is no adversarial continuation episode or repeated game semantics. Tests: `test_marp_exact_and_scalable.py:13`, `test_marp_verification_pipeline.py:97`. |
| 12 | Cost form | The solver uses eight nonnegative components and `total_cost=sum(components.values())` (`repair/objective.py:156`); ranking begins with this scalar (`repair/objective.py:165-174`). It is not the future lexicographic continuation value proposed for v13. Test: `test_marp_contracts_constraints_objective.py:73`. |
| 13 | Future continuation language | Absent. `future_plan_step_ids` in invalidation is a set of current plan steps, not a language of legal future certification updates/contexts. Repository search found no continuation-game contract. |
| 14 | Release-context equivalence | Only a current-context reuse condition exists: `22_RELEASE_CONTEXT_UNCHANGED` (`reverification/reuse_policy.py:353`) and `IncrementalFullEquivalenceChecker` compares current verdict dimensions (`reverification/equivalence.py:61,135`). Neither is quantified future release-context equivalence. |
| 15 | PCF canonicalization | Absent before this batch. ACTAH has a useful semantic fingerprint (`graph/fingerprint.py`) that is order-insensitive for existing graph semantics, but it retains ACTAH IDs and does not canonicalize proof-node renaming, local alpha-renaming, commitment lifecycle or release episodes. Tests: `test_actah_fingerprint_queries.py:40,65`. |
| 16 | Reusable implementation | Strict JSON validation/time helpers (`contracts/common.py`), typed ACTAH graph/provenance, stable hashes, deterministic dependency compilation, invalidation fixed point, mode analysis, MARP authority gates, certificate provenance and offline guards remain useful. They supply source facts and regression oracles only. |
| 17 | Compatibility-only modules | `a_cham/engine.py` remains the compatibility orchestrator; ACTAH graph adapters, current certificate lifecycle, current reuse policy and MARP stay behind explicit v13 adapters. They cannot define `Rel(H)`, commitment lifecycle, a continuation context, or PCF minimality. |
| 18 | Old experiments not v13 theorem evidence | `artifacts/a_cham/reverification*.json`, frozen selective-reverification Gold, current MARP Gold, mode-selection Gold and FireAgent scenario results test the case-study substrate. They cannot evidence full abstraction, canonical minimality, snapshot separation, exponential compression, a lineage lower bound or width/FPT results. |

## Audit conclusion

The old stack is a strong deterministic case-study and compatibility substrate. The critical representation gaps are a full-history aggregate, explicit residual semantics, release episodes, typed proof-field lifecycle, future interfaces, explicit frontier selection and representation-invariant PCF canonicalization. Batch 1 fills those contracts without implementing `Rel(H)` or a continuation game.
