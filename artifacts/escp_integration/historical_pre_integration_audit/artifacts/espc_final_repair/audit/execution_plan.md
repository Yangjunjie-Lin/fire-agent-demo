# ESCP Final Repair — Execution Plan

1. Introduce a single `execute_retrieval_level` boundary with explicit R0–R5 component switches, structured trace, cost/latency, degradation, conflict-directed R5 output, and state-backend R4 refresh.
2. Add round-aware action support rebinding and integrate it before every adaptive proof rebuild/replan.
3. Replace overlap-only proof semantics with structured relevance/entailment, add an offline deterministic provider, and fail closed for critical/formal unknown support.
4. Materialize an Action-centered typed graph in the Evidence Registry and enforce action/precondition endpoint, continuity, registry membership, supporting chunks, contradiction, hub, and confidence rules.
5. Implement requested 4A/4B/4C/ESCP causal switches at their real execution points and verify call counts through execution traces.
6. Add a schema-aware Gold Adapter, applicability-aware metrics, full-split-by-default runner, deterministic checkpoint/resume, and truthful seed status.
7. Add ten end-to-end adversarial pipeline cases while retaining the existing twenty module-level attacks.
8. Exercise deterministic/mock dense and reranker providers offline and record fingerprints/rank deltas/fallbacks.
9. Update CI with focused offline suites plus JUnit and manifest checks.
10. Run focused tests, complete pytest, robustness, ablation smoke, and (resources permitting) the full 300-case dev split; generate fresh artifacts bound to the current code state without claiming formal eligibility.

Safety boundaries remain invariant throughout: deterministic SAFE-Router/Risk/Safety/HITL/Final Gate authority, catalog-only actions, mandatory/block/forbidden/confirmation enforcement, fail-closed behavior, and `real_world_execution_allowed=false`.

## Completion record

Steps 1–9 are complete in the uncommitted development working tree. Step 10 completed the full pytest suite, both robustness protocols, the full causal smoke matrix, and a 300-case full-system dev run. The complete 39-method × 300-case development matrix was not executed because the observed smoke runtime projects to multiple hours; the artifact labels this limitation explicitly and retains deterministic checkpoints.
