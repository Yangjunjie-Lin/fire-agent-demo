# Script Entrypoints

This directory is split by runtime purpose.

- `scripts/admin/`: admin-facing prototype facade and current recommended integrated demo route.
- `scripts/demo/`: module-level demos, regression demos, and older showcase components.
- `scripts/pipeline/`: data-processing and static knowledge refresh scripts. Current admin documentation treats refresh as dry-run / preview-only unless a future task explicitly allows writes.
- Root-level scripts: compatibility wrappers or explicit top-level showcase entrypoints.

## Recommended Current Route

The recommended current integrated route is Admin Full System Walkthrough:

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

This route is research-demo-only. It does not modify `data/processed/`, perform automatic ingestion, start crawlers or schedulers, run full benchmark / ablation, connect real sensors, dispatch responders, or authorize real-world emergency execution.

## Admin Facade

Interactive admin facade:

```powershell
python scripts/admin/01_admin_control_panel_v2.py
```

The admin facade exposes:

- operator/session workflow
- integrated incident walkthrough
- admin HITL workflow state
- read-only Data Browser
- offline knowledge dry-run
- evaluation preview
- capability map
- `evaluation_ablation` versioned reporting component
- full-system walkthrough
- runtime audit / incident JSONL logs

## Older Showcase Entrypoints

These remain useful for module-level demonstration or regression checks:

```powershell
python scripts/showcase_prototype.py --run integrated
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
python scripts/showcase_secure_pipeline.py
```

Module-level examples:

```powershell
python scripts/demo/32_demo_risk_assessment.py
python scripts/demo/34_demo_scenario_matrix.py
python scripts/demo/38_demo_graphrag_evidence_trace.py
python scripts/demo/40_demo_integrated_prototype_walkthrough.py
```

## Pipeline Scripts

Pipeline scripts are retained for controlled data-processing and static-refresh development. Do not use them as an implied automatic ingestion path in the current admin demo.

Dry-run style examples:

```powershell
python scripts/pipeline/08_static_update_sampling.py --no-persist
python scripts/pipeline/09_static_update_review_queue.py --no-llm --no-persist
python scripts/pipeline/10_static_update_ingestion_plan.py --no-persist
```

## Compatibility Wrappers

Numbered root-level demo and pipeline scripts are compatibility wrappers for older commands. New scripts should be added to `scripts/demo/`, `scripts/admin/`, or `scripts/pipeline/` first.
