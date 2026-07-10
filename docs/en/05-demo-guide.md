# Demo Guide

## Canonical Experiment Entrypoint

```powershell
python scripts/run_scenario.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
python scripts/run_scenario.py --scenario "..." --full
python scripts/run_scenario.py --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl --limit 10 --output outputs/manual/results.jsonl
```

This is the canonical offline-safe research entry. Admin Walkthrough below is a **display** entry, not the experiment entry.

## Recommended Display Route (Admin Walkthrough)

Use Admin Full System Walkthrough for the current integrated research prototype demo:

```powershell
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

```powershell
python scripts/admin/01_admin_control_panel_v2.py `
  --non-interactive `
  --full-system-walkthrough `
  --operator Junjie `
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

