# Top-tier Readiness Gate

This gate records honest readiness for FireAgent-Bench / firebench-interop-v1.
Items are `true` only when code, tests, and docs agree. Mock scores are not paper leaderboard evidence.

Status after P0 scientific-validity repair (pending full artifact regeneration on this HEAD):

| Gate | Status | Evidence | Blocker |
|---|---|---|---|
| architecture_ready | partial | Route-first + risk single-source + package `fire_agent_demo.pipeline` | Legacy `run_behavior_demo(execute_modules=True)` compat; scripts/_core_pipeline deprecated wrapper remains |
| module_evaluation_ready | partial | Module tracks + causal call_count=0 for disableable layers | Expert gold sparse; benefit vectors incomplete |
| interop_ready | partial | `schemas/firebench_interop_v1/` + bundles | Shared corpus must not use absolute paths; external baselines not yet executed |
| benchmark_ready | partial | seed_curated + layout contracts + exporter purity tests | synthetic/single-curator; legacy_internal_aggregate ≠ external generalization |
| real_experiment_ready | false | API path exists | Paid keys/budget not approved |
| expert_evaluation_ready | false | Annotation protocol | No independent multi-annotator IAA |
| paper_ready | false | Reproduce entrypoint + manifest schema | Needs regenerated synced artifacts on this HEAD, expert labels, private test, external baselines, stats |

## Hard constraints

- `real_world_execution_allowed` is always `false`
- mock results must not enter final paper leaderboards
- diagnostic_trace_intervention ≠ causal_reexecution
- GraphRAG-style retrieval ≠ full GraphRAG
- seed_curated ≠ expert-adjudicated
- legacy path `external_holdout` → `legacy_internal_aggregate` (not external generalization)
- Exporter must not invent citations/supports/blocked actions/final status
- Risk Assessment is a single pipeline data source (Agent Brain must not recompute)

## Next user-owned steps

1. Expert adjudication + IAA
2. License/permission review for corpora
3. Paid real-LLM experiments
4. Private test split lock
5. External baseline comparison under firebench-interop-v1
6. Confidence intervals / significance tests
