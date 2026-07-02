# Script Entrypoints

This directory is intentionally split by runtime purpose.

- `scripts/demo/`: module-level demos, showcase demos, and the prototype demo control panel.
- `scripts/admin/`: admin shell prototypes that wrap demos into operator/session/workflow lifecycle flows.
- `scripts/pipeline/`: data-processing, processed asset build, and static knowledge refresh scripts.
- Root-level scripts: deprecated compatibility wrappers or explicit top-level showcase entrypoints only.

`scripts/showcase_prototype.py` is the recommended top-level research prototype showcase entrypoint.
All runnable module demos should live under `scripts/demo/`.
Admin lifecycle shells should live under `scripts/admin/`.
All data-processing and static-refresh scripts should live under `scripts/pipeline/`.
Root-level scripts are deprecated compatibility wrappers or explicit top-level showcase entrypoints only.
Root-level scripts should not contain ordinary module-level demo logic.

New scripts should be added to `scripts/demo/`, `scripts/admin/`, or `scripts/pipeline/` first. README and docs examples should recommend the grouped paths, not root-level compatibility wrappers.

## Recommended Entrypoints

Recommended top-level showcase:

```powershell
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
python scripts/showcase_prototype.py --run integrated
```

Control panel implementation: `scripts/demo/39_demo_prototype_control_panel.py`.

Admin lifecycle shell:

```powershell
python scripts/admin/01_admin_control_panel_v2.py
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

Module-level demos:

```powershell
python scripts/demo/32_demo_risk_assessment.py
python scripts/demo/38_demo_graphrag_evidence_trace.py
python scripts/demo/34_demo_scenario_matrix.py
```

Pipeline scripts:

```powershell
python scripts/pipeline/08_static_update_sampling.py --no-persist
python scripts/pipeline/09_static_update_review_queue.py --no-llm --no-persist
python scripts/pipeline/10_static_update_ingestion_plan.py --no-persist
```

## Compatibility Wrappers

Numbered root-level demo and pipeline scripts are kept as thin wrappers for older commands only. They delegate to the grouped entrypoints and should not contain business logic. Do not use root-level compatibility wrappers in README or docs examples.

## Top-Level Showcase

`scripts/showcase_prototype.py` delegates to the prototype control panel and is the preferred entrypoint for methodology consolidation and research prototype walkthroughs.

`scripts/showcase_secure_pipeline.py` is retained as an explicit top-level showcase entrypoint. It launches the secure pipeline demo with preselected showcase arguments and is not a general module-level demo file.

## Admin Shells

`scripts/admin/01_admin_control_panel_v2.py` wraps Integrated Prototype Walkthrough v1 into a v2.0 online incident lifecycle shell with demo operator login, scenario input, HITL workflow review, runtime incident JSONL records, context browsing, and runtime audit JSONL logs. It remains research-demo-only and does not modify processed assets.
