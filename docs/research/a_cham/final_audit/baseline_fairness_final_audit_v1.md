# Baseline Fairness Final Audit v1

All methods use the same public instance projection, frozen seed/config, local
verifier/evaluator, 30-second per-instance budget, and offline/no-persistence
boundary. The registry is `benchmarks/dap_bench/releases/v1/baseline_registry.json`.

| Method | Implementation | Fidelity | Input/resource/verifier/time/model parity | Limitation / strawman risk | Status |
| --- | --- | --- | --- | --- | --- |
| Prompt-only LLM | APPROXIMATION_OFFLINE | controlled schema-only heuristic | same public input/verifier; no live model | no dependency model; not a real LLM reproduction | QUALIFIED |
| Full LLM Replanning | APPROXIMATION_OFFLINE | deterministic adapter | same input/verifier/budget; temperature 0 contract | no selective proof reuse; no paid model run | QUALIFIED |
| Full Pipeline Re-run | IMPLEMENTED_DETERMINISTIC | frozen deterministic rerun | same input/verifier/time boundary | intentionally pays full rerun cost | VERIFIED |
| Threshold Router | IMPLEMENTED | frozen severity threshold | same input/verifier/budget | surface baseline; does not model assurance | VERIFIED AS BASELINE |
| Classical Plan Repair | IMPLEMENTED_APPROXIMATION | action/step edit distance | same public input/verifier | no assurance cost; not a literature implementation | QUALIFIED |
| Generic ATMS/TMS | IMPLEMENTED_APPROXIMATION | dependency closure adapter | same public input/verifier | no ACTAH cut/dominator or certificate lifecycle | QUALIFIED |
| PRIAR-style Dependency Repair | IMPLEMENTED_APPROXIMATION | action dependency repair | same public input/verifier | no certificate lifecycle | QUALIFIED |
| Policy Trajectory Guard | IMPLEMENTED_APPROXIMATION | trajectory policy check | same public input/verifier | no dependency semantics | QUALIFIED |
| Verification-Aware Planner | IMPLEMENTED_APPROXIMATION | verifier-flag planning adapter | same public input/verifier | no full lifecycle | QUALIFIED |
| Dynamic Assurance Case | IMPLEMENTED_APPROXIMATION | change-impact adapter | same public input/verifier | no MARP/selective proof reuse | QUALIFIED |
| A-CHAM | IMPLEMENTED_DETERMINISTIC | full frozen offline chain | same public projection; deterministic authority/oracle | structured completeness and efficiency limits | VERIFIED WITH QUALIFICATION |

No baseline is described as a full external reimplementation. Formal result
files retain baseline failures rather than filtering them. In particular the
formal result matrix records A-CHAM safety gates at 0 unsafe release/repair,
while approximation baseline failures remain in their error taxonomies. Safety
comparisons are not statistically significant when all methods also produce
zero unsafe release; superiority claims are therefore disallowed.

