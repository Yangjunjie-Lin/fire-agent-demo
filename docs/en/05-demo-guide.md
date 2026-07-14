# Demo Guide (alias)

> Prefer [`06-demo-and-presentation-guide.md`](06-demo-and-presentation-guide.md).

## Canonical Experiment Entrypoint

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --full
```

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json
```

```bash
python scripts/evaluation/fireagent_bench/compare_methods.py \
  --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl \
  --llm-mode mock
```

This project does not train or fine-tune foundation language models.

Formal freeze:

```bash
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --require-clean-start \
  --verify-deterministic
```

Admin walkthrough (display only): see [`06-demo-and-presentation-guide.md`](06-demo-and-presentation-guide.md).
