# Legacy public outputs

Regenerable mock/API evaluation outputs for the `test_public` (legacy public)
cohort. Parent layout and regeneration notes:

See [`../README.md`](../README.md).

## Paths

| Role | Path |
|---|---|
| Cases | `benchmarks/fireagent_bench_v1/cases/test_public.jsonl` |
| This directory | `outputs/fireagent_bench_v1/legacy_public/` |
| Seed curated (official dense seed) | `outputs/fireagent_bench_v1/seed_curated/` |

Committed mock artifacts are reproducible offline snapshots. API-mode outputs
must be named separately and must record model/provider configuration. No
artifact may set `real_world_execution_allowed` to true.
