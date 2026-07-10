# Demo Guide

## Canonical Experiment Entrypoint

`scripts/run_scenario.py` is the offline-safe research entry. It supports only `full_system` and true causal re-execution methods. Diagnostic baselines use `compare_methods.py`. Persistence is always off (no `--no-persist` / `--allow-runtime-write`). `--evaluate` requires `--dataset` or `--case-file` with full canonical cases (`validate_case`); do not pass `--gold` — the dataset is the Gold source.

Scenario inference:

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --full
```

Benchmark evaluation:

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json
```

Baseline / diagnostic:

```bash
python scripts/evaluation/fireagent_bench/compare_methods.py \
  --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl \
  --llm-mode mock
```

This project does not train or fine-tune foundation language models. LLM APIs are used only as constrained inference components; optimization focuses on resource enrichment, system weight and threshold calibration, ablation, and benchmark-driven evaluation.

Formal freeze (clean committed HEAD, not behind `main`):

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

Admin Walkthrough below is a **display** entry, not the experiment entry.

## Recommended Display Route (Admin Walkthrough)

Use Admin Full System Walkthrough for the current integrated research prototype demo:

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

This route is safe by default:

- no automatic ingestion
- no processed asset modification
- no crawler or scheduler execution
- no full benchmark / scenario matrix / ablation execution
- no real-world execution authorization
- LLM briefing disabled by default

## Older Showcase Routes

These remain available for module-level demonstration or regression checks:

```powershell
python scripts/showcase_prototype.py --run integrated
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

Module-level demos:

```powershell
python scripts/demo/32_demo_risk_assessment.py
python scripts/demo/38_demo_graphrag_evidence_trace.py
python scripts/demo/34_demo_scenario_matrix.py
python scripts/demo/40_demo_integrated_prototype_walkthrough.py
```

LLM-related demos remain optional and must not override deterministic safety gates:

```powershell
python scripts/demo/25_demo_llm_briefing.py
python scripts/demo/26_demo_llm_agent_brain.py
python scripts/demo/28_demo_llm_output_safety.py
```

## Static Refresh / Pipeline

Use dry-run / no-persist style commands for review:

```powershell
python scripts/pipeline/08_static_update_sampling.py --no-persist
python scripts/pipeline/09_static_update_review_queue.py --no-llm --no-persist
python scripts/pipeline/10_static_update_ingestion_plan.py --no-persist
```

Static Knowledge Refresh does not automatically ingest into processed assets in the current admin demo.

## Secure Pipeline Showcase

For Crypto Auth, Key Management, Audit Layer, and the secure wrapper:

```powershell
python scripts/showcase_secure_pipeline.py
```

This command is the secure pipeline showcase, not the current full-system research prototype route.

## Safety Notes

- The LLM does not create evidence IDs.
- The LLM does not add unsupported actions.
- The LLM does not override Safety Checker.
- The LLM does not bypass HITL.
- Safety Checker does not authorize real-world execution.
- Evaluation preview is not full benchmark execution.
- Canonical `run_scenario.py` never persists runtime / processed assets; `--output` writes only the run result file.
