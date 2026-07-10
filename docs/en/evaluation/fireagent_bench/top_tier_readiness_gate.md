# Top-tier Readiness Gate

This gate records honest readiness for FireAgent-Bench / firebench-interop-v1.
Items are `true` only when code, tests, and docs agree. Mock scores are not paper leaderboard evidence.

Status after final IO/privacy closure on `evaluation/benchmark-v1`:

| Gate | Status | Evidence | Blocker |
|---|---|---|---|
| architecture_ready | partial | Route-first + risk single-source + `fire_agent_demo.pipeline` | Legacy `run_behavior_demo(execute_modules=True)` compat wrapper remains |
| module_evaluation_ready | partial | Module tracks + causal call_count=0 for disableable layers | Expert gold sparse; benefit vectors incomplete |
| interop_ready | partial | Whitelist runner + opaque IDs + formal schema/evaluator/comparison | Shared-corpus license pending; external baseline predictions awaiting; controlled model_id not filled for paper rank |
| benchmark_ready | partial | seed/public contracts + exporter purity + error-analysis null-aware strict | synthetic/single-curator; legacy_internal_aggregate ≠ external generalization |
| real_experiment_ready | false | API path exists | Paid keys/budget not approved |
| expert_evaluation_ready | false | Annotation protocol | No independent multi-annotator IAA |
| paper_ready | false | Result registry + paper report builders | Needs clean-at-start full regenerate, expert labels, private test, external baselines, stats |

## Hard constraints

- `real_world_execution_allowed` is always `false`
- mock results must not enter final paper leaderboards
- diagnostic_trace_intervention ≠ causal_reexecution
- Runner bundles must not leak category/severity/track/source metadata
- Formal Track A predictions must not invent IDs or decision semantics
- Controlled and native-system comparisons must not be mixed
- Shared corpus redistribution requires verified license evidence
- Exporter must not invent citations/supports/blocked actions/final status
- Risk Assessment is a single pipeline data source (Agent Brain must not recompute)
- Numeric `0.0` must not be treated as missing via `or` fallbacks

## Next user-owned steps

1. Expert adjudication + IAA
2. License/permission review for corpora (before shared_corpus track)
3. Paid real-LLM experiments
4. Private test split lock
5. External baseline predictions under firebench-interop-v1
6. Confidence intervals / significance tests
