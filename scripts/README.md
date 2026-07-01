# Script Entrypoints

This directory is intentionally split by runtime purpose.

- `scripts/demo/`: module-level demos, showcase demos, and the prototype control panel.
- `scripts/pipeline/`: data-processing, processed asset build, and static knowledge refresh scripts.
- Root-level scripts: deprecated compatibility wrappers or explicit top-level showcase entrypoints only.

`scripts/showcase_prototype.py` is the recommended top-level research prototype showcase entrypoint.
All runnable demos should live under `scripts/demo/`.
All data-processing and static-refresh scripts should live under `scripts/pipeline/`.
Root-level scripts are deprecated compatibility wrappers or explicit top-level showcase entrypoints only.
Root-level scripts should not contain ordinary module-level demo logic.

New scripts should be added to `scripts/demo/` or `scripts/pipeline/` first. README and docs examples should recommend the grouped paths, not root-level compatibility wrappers.

## Recommended Entrypoints

Recommended top-level showcase:

```powershell
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

Internal control panel entrypoint:

```powershell
python scripts/demo/prototype_control_panel.py --run full
```

Module-level demos:

```powershell
python scripts/demo/32_demo_risk_assessment.py
python scripts/demo/38_demo_graphrag_evidence_trace.py
python scripts/demo/34_demo_scenario_matrix.py
```

Pipeline scripts:

```powershell
python scripts/pipeline/08_static_update_sampling.py
python scripts/pipeline/09_static_update_review_queue.py
python scripts/pipeline/10_static_update_ingestion_plan.py
```

## Compatibility Wrappers

Numbered root-level demo and pipeline scripts are kept as thin wrappers for older commands, for example:

```powershell
python scripts/32_demo_risk_assessment.py
python scripts/run_data_pipeline.py
```

These wrappers delegate to the grouped entrypoints and should not contain business logic.

## Top-Level Showcase

`scripts/showcase_prototype.py` delegates to the prototype control panel and is the preferred entrypoint for methodology consolidation and research prototype walkthroughs.

`scripts/showcase_secure_pipeline.py` is retained as an explicit top-level showcase entrypoint. It launches the secure pipeline demo with preselected showcase arguments and is not a general module-level demo file.
