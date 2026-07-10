# Evaluation and Reproducibility

Index for FireAgent-Bench, interop, and artifact freeze. Detailed docs: [`evaluation/fireagent_bench/README.md`](evaluation/fireagent_bench/README.md). Chinese: [`../zh-CN/05-评估与复现.md`](../zh-CN/05-评估与复现.md).

## Evaluate

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json

python scripts/evaluation/fireagent_bench/compare_methods.py \
  --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl \
  --llm-mode mock
```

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

`legacy_internal_aggregate` is an **internal** aggregate only. Do not treat it as an external generalization set.
