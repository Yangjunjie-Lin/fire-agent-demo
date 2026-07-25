# CCCS Baseline Fidelity Matrix

Legacy methods remain available under their historical IDs. They are not
silently promoted to formal reproductions of Context-Fibred Open-Product
Quotient Synthesis.

| method_id | source_reference | implementation_type | faithfulness | supported_outputs | unsupported_outputs | known_limitations | paper_baseline_eligible |
|---|---|---|---|---|---|---|---|
| Prompt-only LLM | frozen DAP-Bench v1 registry | heuristic adapter | HEURISTIC_ADAPTER | bounded prediction schema | context arena, feature quotient, oracle transitions, release proof | offline prompt-shaped heuristic | false |
| Full LLM Replanning | frozen DAP-Bench v1 registry | heuristic adapter | HEURISTIC_ADAPTER | full-plan prediction schema | open-product semantics and release class | no selective proof reuse | false |
| Threshold Router | frozen DAP-Bench v1 registry | heuristic adapter | HEURISTIC_ADAPTER | threshold mode prediction | typed resources and context fibres | surface thresholds | false |
| Classical Plan Repair | frozen DAP-Bench v1 registry | heuristic adapter | HEURISTIC_ADAPTER | edit-distance repair prediction | certificate correlations and two-slice factors | no proof lifecycle | false |
| Generic ATMS/TMS | frozen DAP-Bench v1 registry | heuristic adapter | HEURISTIC_ADAPTER | dependency closure prediction | joint registered factors | generic closure only | false |
| PRIAR-style | frozen DAP-Bench v1 registry | heuristic adapter | HEURISTIC_ADAPTER | dependency/plan reuse prediction | CCCS quotient and oracle | no certificate lifecycle | false |
| Policy Trajectory Guard | frozen DAP-Bench v1 registry | heuristic adapter | HEURISTIC_ADAPTER | policy guard prediction | owner-indexed coalgebra | no resource semantics | false |
| Verification-Aware Planner | frozen DAP-Bench v1 registry | heuristic adapter | HEURISTIC_ADAPTER | verifier-aware prediction | context-preserving transitions | no full lifecycle | false |
| Dynamic Assurance Case | frozen DAP-Bench v1 registry | heuristic adapter | HEURISTIC_ADAPTER | change-impact prediction | universal release and feature adequacy | no CCCS constructor | false |
| A-CHAM | frozen DAP-Bench v1 registry and ACTAH adapter | heuristic adapter | HEURISTIC_ADAPTER | deterministic legacy prediction | frozen CCCS algorithm and theorem objects | dependency closure, cut-aware mode and current reverification are not CCCS | false |
| Full Pipeline Re-run | frozen DAP-Bench v1 registry | legacy deterministic adapter | LEGACY_BASELINE | deterministic full rerun prediction | CCCS quotient and release semantics | operational pipeline adapter | false |

No external literature method is counted as a formal baseline in this batch;
citations, versions and package commits must be added before any paper-facing
comparison is run.

