# A-CHAM Research Freeze

This directory is the canonical documentation entry point for the frozen
research baseline for Action-Centered Heterogeneous Assurance Maintenance
(A-CHAM) and its representation, Action-Centered Temporal Assurance
Hypergraph (ACTAH).

## Freeze identity

- Document version: `a-cham-freeze-v1`
- Freeze date: `2026-07-20`
- Audited branch: `feat/research-grade-evaluation-hardening`
- Audited commit: `05fc258 feat: harden research evaluation and evidence gating`
- Target branch: `develop` (not checked out; no branch operation was performed)
- Workspace at Prompt 1 audit start: untracked Prompt 1 documents only; no
  pre-existing runtime changes were overwritten
- Online runtime change in this audit: none; Prompts 2-8 add only the explicit
  offline assurance packages, schemas, store and scripts described below

## Prompt 2 status

Prompt 2 is implemented as an explicit offline contract, migration, repository
and adapter foundation. Its changes are uncommitted in the same workspace and
do not wire persistence into the normal runtime. The Prompt 2 report is
`prompt2_implementation_report.md`; it does not authorize ACTAH or later
maintenance algorithms.

## Prompt 3 status

Prompt 3 adds the canonical offline normalization, explicit dependency mapping,
initial certificate compilation and transactional persistence service. It does
not implement ACTAH, automatic/transitive dependency compilation or temporal
invalidation.

## Prompt 4 status

Prompt 4 adds the canonical offline ACTAH typed temporal hypergraph,
deterministic validator, stable fingerprint/serialization, structural queries
and immutable graph snapshot persistence. It does not implement automatic
dependency discovery, invalidation propagation or later A-CHAM algorithms.

## Prompt 5 status

Prompt 5 adds the canonical deterministic Dependency Compiler, ten structured
extractors, independent completeness expectations, immutable audit persistence
and leakage-separated formal/fire gold evaluation. It does not implement
invalidation propagation, automatic certificate revocation, mode selection,
repair or selective re-verification.

## Prompt 6 status

Prompt 6 adds the canonical deterministic invalidation package, eight-event
admission and exact mapping, logical/impact closure, irreversible certificate
revocation, release lifecycle state, migration 004, independent full oracle,
differential metrics, counterexample retention and an offline demo. Its bounded
formal Gates pass. It does not add an online hook, mode selection, plan repair,
certificate reissue or selective re-verification.

## Prompt 7 status

Prompt 7 adds the unique deterministic four-mode selector, impact/segment
analysis, exact or bounded-conservative assurance cuts and dominators, verified
alternative/global-assumption/local-feasibility/hard-invariant analyses,
migration 005, immutable decisions, gold/baseline evaluation and an offline
closure. It does not execute a repair/replan, create a PlanVersion, reissue a
certificate, selectively re-verify or add an online hook.

## Prompt 8 status

Prompt 8 adds the canonical offline MARP problem/cost/solution Contracts, one
hard-constraint compiler, OR-Tools CP-SAT exact oracle, bounded scalable
solver, existing-authority verification chain, accepted new-lineage lifecycle,
migration 006, fixed baselines, 24-case evaluation and counterexamples. Its
bounded internal gates pass. It does not add an online hook, real-world
execution, a release authority, selective re-verification, DAP-Bench, or an
external-validity claim.

The repository code and tests are the evidence authority. These documents are
the research-scope authority. A statement here must not upgrade a
`PARTIAL`, `PROTOTYPE_ONLY`, `DECLARED_ONLY`, `MISSING`, or
`BLOCKER_FOR_LATER_PROMPT` capability into an implemented algorithm.

## Document precedence

1. Runtime contracts and schemas under `src/fire_agent_demo/runtime/contracts`,
   `src/fire_agent_demo/runtime/assurance/contracts`, and `schemas/` define
   executable authority and data validity in their respective runtime and
   offline-assurance boundaries.
2. The audit and capability documents in this directory define the frozen
   research scope and the evidence-backed baseline.
3. Existing design and evaluation documents provide context only when they do
   not contradict the two sources above.

## Reading order

1. [frozen_scope_v1.md](frozen_scope_v1.md)
2. [architecture_baseline_v1.md](architecture_baseline_v1.md)
3. [authority_boundary_audit_v1.md](authority_boundary_audit_v1.md)
4. [current_capability_matrix_v1.md](current_capability_matrix_v1.md)
5. [a_cham_gap_analysis_v1.md](a_cham_gap_analysis_v1.md)
6. [implementation_dependency_map_v1.md](implementation_dependency_map_v1.md)
7. [acceptance_gates_v1.md](acceptance_gates_v1.md)
8. [risk_register_v1.md](risk_register_v1.md)
9. [prompt_sequence_v1.md](prompt_sequence_v1.md)
10. [schema_and_persistence_v1.md](schema_and_persistence_v1.md)
11. [migration_manifest_v1.md](migration_manifest_v1.md)
12. [contract_catalog_v1.md](contract_catalog_v1.md)
13. [prompt2_implementation_report.md](prompt2_implementation_report.md)
14. [escp_assurance_adapter_v1.md](escp_assurance_adapter_v1.md)
15. [dependency_mapping_manifest_v1.md](dependency_mapping_manifest_v1.md)
16. [certificate_compilation_semantics_v1.md](certificate_compilation_semantics_v1.md)
17. [prompt3_implementation_report.md](prompt3_implementation_report.md)
18. [actah_formal_model_v1.md](actah_formal_model_v1.md)
19. [actah_node_edge_catalog_v1.md](actah_node_edge_catalog_v1.md)
20. [actah_semantic_validation_v1.md](actah_semantic_validation_v1.md)
21. [actah_serialization_fingerprint_v1.md](actah_serialization_fingerprint_v1.md)
22. [prompt4_implementation_report.md](prompt4_implementation_report.md)
23. [dependency_compiler_design_v1.md](dependency_compiler_design_v1.md)
24. [dependency_extractor_catalog_v1.md](dependency_extractor_catalog_v1.md)
25. [dependency_completeness_semantics_v1.md](dependency_completeness_semantics_v1.md)
26. [dependency_gold_evaluation_v1.md](dependency_gold_evaluation_v1.md)
27. [prompt5_implementation_report.md](prompt5_implementation_report.md)
28. [invalidation_event_semantics_v1.md](invalidation_event_semantics_v1.md)
29. [invalidation_propagation_algorithm_v1.md](invalidation_propagation_algorithm_v1.md)
30. [certificate_revocation_semantics_v1.md](certificate_revocation_semantics_v1.md)
31. [soundness_properties_v1.md](soundness_properties_v1.md)
32. [invalidation_differential_evaluation_v1.md](invalidation_differential_evaluation_v1.md)
33. [prompt6_implementation_report.md](prompt6_implementation_report.md)
34. [assurance_mode_semantics_v1.md](assurance_mode_semantics_v1.md)
35. [assurance_cut_set_algorithm_v1.md](assurance_cut_set_algorithm_v1.md)
36. [assurance_dominator_algorithm_v1.md](assurance_dominator_algorithm_v1.md)
37. [local_repair_feasibility_v1.md](local_repair_feasibility_v1.md)
38. [mode_selection_evaluation_v1.md](mode_selection_evaluation_v1.md)
39. [prompt7_implementation_report.md](prompt7_implementation_report.md)
40. [marp_formal_problem_v1.md](marp_formal_problem_v1.md)
41. [marp_cost_model_v1.md](marp_cost_model_v1.md)
42. [marp_exact_solver_v1.md](marp_exact_solver_v1.md)
43. [marp_scalable_solver_v1.md](marp_scalable_solver_v1.md)
44. [repair_verification_lifecycle_v1.md](repair_verification_lifecycle_v1.md)
45. [repair_evaluation_v1.md](repair_evaluation_v1.md)
46. [prompt8_implementation_report.md](prompt8_implementation_report.md)

## Frozen prompt order

The work items remain frozen as Prompt 2 through Prompt 11 in the exact order
in `prompt_sequence_v1.md`; Prompt 1 is the baseline audit and Prompts 2-8 now
have implementation evidence. No prompt may add a fifth processing mode, a
second online LLM, a new Agent, a field-actuation path, or an alternative
top-level architecture.

## Scope lock

This folder does not authorize implementation beyond its current prompt.
Transitive causal discovery beyond structured sources, online invalidation,
selective re-verification and DAP-Bench remain future work. MARP is implemented
only inside the bounded offline scope documented here. Any change that expands those boundaries
requires a new explicitly approved scope version; it must not be smuggled into
a maintenance prompt.
