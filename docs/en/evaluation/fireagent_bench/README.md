# FireAgent-Bench documentation (English)

Index for FireAgent-Bench v1 evaluation docs.

## Canonical paths

| Asset | Location |
|---|---|
| Cases | `benchmarks/fireagent_bench_v1/cases/` |
| Schemas | `schemas/fireagent_bench_v1/` |
| Outputs | `outputs/fireagent_bench_v1/` |
| Paper artifacts | `artifacts/fireagent_bench_v1/paper/` |
| Annotation | `benchmarks/fireagent_bench_v1/annotation/` |
| Path Registry | `src/fire_agent_demo/control_planes/evaluation/fireagent_bench/core/artifact_paths.py` |
| Reproduce script | `scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py` |

## Documents in this folder

| Doc | Topic |
|---|---|
| [reproducibility.md](reproducibility.md) | Offline mock reproduction and manifests |
| [module_level_evaluation.md](module_level_evaluation.md) | Module tracks and causal vs diagnostic protocols |
| [research_claims_and_evidence.md](research_claims_and_evidence.md) | Claims vs evidence map |
| [firebench_interop_v1.md](firebench_interop_v1.md) | Cross-repo interop protocol |
| [external_baseline_comparison.md](external_baseline_comparison.md) | External baseline comparison notes |
| [paper_experiment_protocol.md](paper_experiment_protocol.md) | Paper experiment protocol |
| [top_tier_readiness_gate.md](top_tier_readiness_gate.md) | Readiness gate checklist |

## Split naming

- `seed_curated`: synthetic/template-based, single-curator
- `legacy_internal_aggregate`: formerly misnamed `external_holdout` (legacy path); internal aggregate only — not external generalization
