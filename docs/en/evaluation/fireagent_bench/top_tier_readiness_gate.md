# Top-tier Readiness Gate

This gate records honest readiness for FireAgent-Bench / firebench-interop-v1.
Items are `true` only when code, tests, and docs agree. Mock scores are not paper leaderboard evidence.

| Gate | Status | Evidence | Blocker |
|---|---|---|---|
| architecture_ready | true | `scripts/_core_pipeline.py` route-first order; `src/fire_agent_demo/agent/execution_controller.py`; `tests/modules/brain_router/test_route_first_execution.py` | Legacy `run_behavior_demo(execute_modules=True)` compat path still exists for older tests |
| module_evaluation_ready | true | `src/fire_agent_demo/evaluation/module_tracks/`; `docs/module_level_evaluation.md` | Several tracks still lack dense expert gold; benefit vectors incomplete without full causal re-runs |
| interop_ready | true | `schemas/firebench_interop_v1/`; `docs/firebench_interop_v1.md`; `scripts/evaluation/interop/` | External baseline repos must adopt the same schema without importing this package |
| benchmark_ready | partial | FireAgent-Bench seed_curated + consistency tests | seed_curated is synthetic/single-curator; legacy_internal_aggregate is not external generalization |
| real_experiment_ready | false | Runner supports `llm_mode=api` but paid runs are manual | User must supply keys, budgets, and approve paid API runs |
| expert_evaluation_ready | false | Annotation protocol exists | Independent multi-annotator labeling + IAA not performed |
| paper_ready | false | Paper-style report + reproduce entrypoint exist | Needs expert labels, private test, external baselines, real-LLM leaderboard, stats |

## Hard constraints

- `real_world_execution_allowed` is always `false`
- mock results must not enter final paper leaderboards
- diagnostic_trace_intervention ≠ causal_reexecution
- GraphRAG-style retrieval ≠ full GraphRAG
- seed_curated ≠ expert-adjudicated
- legacy path `external_holdout` → document as `legacy_internal_aggregate` (not external generalization)

## Next user-owned steps

1. Expert adjudication + IAA
2. License/permission review for corpora
3. Paid real-LLM experiments
4. Private test split lock
5. External baseline comparison under firebench-interop-v1
