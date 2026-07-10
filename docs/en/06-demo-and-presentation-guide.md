# Demo and Presentation Guide

Experiment entry remains `scripts/run_scenario.py`. Admin is display-only.

This project does not train or fine-tune foundation language models. `real_world_execution_allowed=false`.

## Scenario demo

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --full
```

## Evaluate / compare (for slides)

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json

python scripts/evaluation/fireagent_bench/compare_methods.py \
  --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl \
  --llm-mode mock
```

## Artifact freeze

```bash
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --preflight-only \
  --require-clean-start
```

## Admin walkthrough (display)

```powershell
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

```powershell
python scripts/admin/01_admin_control_panel_v2.py `
  --non-interactive `
  --full-system-walkthrough `
  --operator junjie `
  --admin-password demo-admin `
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" `
  --review pending `
  --no-runtime-write
```

## Safety notes

- LLM does not create evidence IDs or override Safety Checker / HITL.
- Canonical `run_scenario.py` never persists runtime / processed assets; `--output` writes only the run result file.
- Readiness gate: [`evaluation/fireagent_bench/top_tier_readiness_gate.md`](evaluation/fireagent_bench/top_tier_readiness_gate.md).

Chinese: [`../zh-CN/06-演示与汇报指南.md`](../zh-CN/06-演示与汇报指南.md).
