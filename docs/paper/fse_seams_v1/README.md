# FSE/SEAMS paper freeze v1

This directory freezes the Phase A paper position around **dynamic assurance
maintenance**, not a release claim. The central statement is:

> A-CHAM uses an action-centered temporal assurance hypergraph to maintain
> safety assurance after changes in rules, evidence, operational state,
> resources, and human confirmations. It performs scoped invalidation,
> assurance-aware mode selection, minimum assurance restoration, selective
> re-verification, and authority-preserving certificate re-issuance.

The freeze is grounded in tracked evidence. The compact reproduction artifact
is `research_artifacts/a_cham_method_reproduction_v1/runs/offline-method-v1-seed-20260722`;
the larger audit is under `docs/research/a_cham/final_audit`; DAP-Bench v1 is
under `benchmarks/dap_bench/data/v1`. No expert agreement value is claimed.

Status semantics for this freeze:

- `PAPER_DRAFT_READY=true`: claims and wording are frozen for drafting.
- `EXPERT_PACKAGE_FROZEN` is tracked separately by `expert_validation/v1`.
- `MAIN_RELEASE_READY=false`: no production or real-world execution claim.

Start with `paper_scope.md`, `research_questions.md`, and
`claim_evidence_matrix.md`. Strong statements that must not enter the paper are
in `unsupported_claims.md`.
