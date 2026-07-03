# Script Entrypoints

This directory is organized around the current three-layer safe integration strategy.

Current milestone:

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

## Recommended Integrated Route

The recommended presentation and retrospective route remains Admin Full System Walkthrough:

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

The newer scripts do not replace this route. They provide smaller smoke and integration checks for regression, supervisor demo preparation, and future Capability Invocation Matrix work.

## Three-layer Structure

| Layer | Directory | Purpose |
| --- | --- | --- |
| Layer 1 | `scripts/smoke/` | Module-level smoke invocation for one safe capability or adapter |
| Layer 2 | `scripts/integration/` | Cross-module link checks without changing system state |
| Layer 3 | `scripts/full_system/` | Safe full-system walkthrough wrappers |

## Directory Roles

- `scripts/admin/`: main admin facade and current recommended integrated route.
- `scripts/smoke/`: bounded module-level smoke scripts.
- `scripts/integration/`: bounded cross-module link scripts.
- `scripts/full_system/`: one-shot safe full-system wrapper.
- `scripts/pipeline/`: controlled data-processing and static refresh scripts; not automatic ingestion paths.
- `scripts/demo/`: historical module-level demos and implementation entrypoints retained for regression.
- `scripts/legacy/`: archive notes for legacy paths and compatibility wrappers.
- Root-level numbered scripts: deprecated compatibility wrappers retained for old commands.

## Smoke Scripts

```powershell
python scripts/smoke/01_smoke_capability_map.py
python scripts/smoke/02_smoke_online_incident_flow.py
python scripts/smoke/03_smoke_data_browser_readonly.py
python scripts/smoke/04_smoke_offline_knowledge_dryrun.py
python scripts/smoke/05_smoke_evaluation_preview.py
python scripts/smoke/06_smoke_versioned_evaluation_summary.py
python scripts/smoke/07_smoke_full_system_walkthrough.py --no-runtime-write
```

Smoke scripts output bounded JSON and default to no runtime writes unless `--runtime-write` is explicitly provided.

## Integration Scripts

```powershell
python scripts/integration/01_online_to_data_browser.py
python scripts/integration/02_online_to_evaluation.py
python scripts/integration/03_offline_to_data_browser.py
python scripts/integration/04_offline_to_evaluation.py
python scripts/integration/05_evaluation_to_versioned_summary.py
```

Integration scripts demonstrate current safe cross-module links. They do not dump full context, evidence chunks, rule bodies, file contents, schema previews, or raw warning text.

## Full-system Wrapper

```powershell
python scripts/full_system/01_full_system_walkthrough.py --no-runtime-write
```

This wrapper calls the same `PrototypeAdminApp.full_system_walkthrough(...)` path used by the admin facade. It does not duplicate core business logic.

## Pipeline Scripts

Pipeline scripts are retained for controlled data-processing and static-refresh development. Current admin documentation treats offline knowledge flow as dry-run only.

Dry-run style examples:

```powershell
python scripts/pipeline/08_static_update_sampling.py --no-persist
python scripts/pipeline/09_static_update_review_queue.py --no-llm --no-persist
python scripts/pipeline/10_static_update_ingestion_plan.py --no-persist
```

## Legacy Paths

Older showcase and module demos remain available for regression and traceability:

```powershell
python scripts/showcase_prototype.py --run integrated
python scripts/showcase_prototype.py --run full
python scripts/showcase_secure_pipeline.py
```

See [legacy/README.md](legacy/README.md) for how historical paths are classified.

## Safety Boundaries

No current script should:

- authorize real-world emergency execution
- dispatch responders
- connect to real sensors
- start servers
- start crawlers or schedulers
- perform automatic ingestion
- write `data/raw/`, `data/interim/`, or `data/processed/`
- rebuild KG or vector DB assets
- run full benchmark, scenario matrix execution, or ablation execution
- enable LLM by default
- call external network resources

