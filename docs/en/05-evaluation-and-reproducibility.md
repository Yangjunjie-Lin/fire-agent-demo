# Evaluation and Reproducibility

Index for FireAgent-Bench, interop, and artifact freeze. Detailed docs: [`evaluation/fireagent_bench/README.md`](evaluation/fireagent_bench/README.md). Chinese: [`../zh-CN/05-评估与复现.md`](../zh-CN/05-评估与复现.md).

## Evaluate

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --resource-config configs/resources/default_v1.yaml \
  --runtime-config configs/runtime/default_v1.yaml \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json

python scripts/evaluation/fireagent_bench/compare_methods.py \
  --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl \
  --llm-mode mock
```

## Resource experiments (large-scale)

```bash
python scripts/evaluation/fireagent_bench/run_resource_experiment.py \
  --config configs/experiments/resource_benchmark_v1.yaml

python scripts/evaluation/fireagent_bench/compare_resource_bundles.py \
  --runs \
    outputs/resource_experiments/resource_v1/RUN_ID \
    outputs/resource_experiments/resource_v2/RUN_ID \
  --output outputs/resource_experiments/comparisons/resource_v1_vs_v2
```

Sharding / resume / metrics: [`07-resource-configuration-and-large-scale-experiments.md`](07-resource-configuration-and-large-scale-experiments.md).

Fixed semantics (short): warmup **copies** cases (does not shrink the formal scoring set); repetitions use `execution_id`; ablation records effective resource SHA; `paper_v1.yaml` has `resource_experiment_required: false` (formal resource paper claim not frozen). Committed `test_status` may refer to an earlier formal run — re-validate on a clean HEAD.

## Artifact freeze (only)

```bash
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --preflight-only \
  --require-clean-start

python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --require-clean-start \
  --verify-deterministic
```

`paper_v1.yaml` has `resource_experiment_required: false`. Committed `test_status` may refer to an earlier formal run — re-validate on a clean HEAD.

`legacy_internal_aggregate` is an **internal** aggregate only. Do not treat it as an external generalization set.
