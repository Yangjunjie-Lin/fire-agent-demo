# Fire Emergency Agent Demo

[中文说明](README.zh-CN.md) | English

Fire Emergency Agent Demo is a **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype for fire emergency decision support.

> Research demo only. This repository does not authorize real-world emergency execution.

## Current Status

Current milestone:

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

The project has converged from separate demos into a safe-by-default research prototype. It combines static rules, GraphRAG-ready evidence, dynamic fireground state, risk / confidence assessment, Safety Checker / HITL, bounded admin data browsing, offline knowledge dry-run, preview-only evaluation, versioned evaluation summary, and a full-system admin walkthrough.

This milestone completes a safe-by-default integration loop. It does not mean every module is fully enabled as a real workflow.

Completed capability areas:

- Integrated Prototype Walkthrough v1
- Prototype Admin Control Panel v2.0 / `PrototypeAdminApp`
- Capability Map + Result Envelope
- Read-only Data Browser summary
- Offline Knowledge Flow dry-run adapter
- Evaluation + Ablation preview adapter
- Online / offline cross-module links
- Versioned Evaluation Summary v1
- Admin Full System Walkthrough v1
- Runtime Store + Audit JSONL records
- Safety Checker / HITL boundary
- GraphRAG-ready evidence traceability, evidence bundle, and citation audit

Preview, dry-run, or disabled-by-design areas:

- Offline Knowledge Flow is dry-run only; it does not run crawlers, schedulers, ingestion, KG rebuilds, or processed asset writes.
- Evaluation + Ablation is preview only; it does not execute full benchmark, scenario matrix, ablation, or experiment/report databases.
- Data Browser is read-only metadata summary only.
- LLM briefing is optional and disabled by default.
- Real-world emergency execution and production dispatch are forbidden by design.
- No real sensors, BIM, GIS, IoT, dispatch systems, Neo4j, vector DB, or UI server are started by the admin demo.

## Current Demo Entry Points

Recommended current route for retrospective/demo presentation:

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

Focused verification:

```powershell
python -m unittest tests/test_admin_control_panel_v2.py -v
```

`--full-system-walkthrough` is the recommended current demo route. It produces a bounded full-system summary across online incident flow, HITL/admin workflow state, read-only data browser, offline knowledge dry-run, evaluation preview, and versioned evaluation summary.

Use the integrated walkthrough for an executable end-to-end prototype trace:

```powershell
python scripts/showcase_prototype.py --run integrated
```

Use Admin Control Panel v2.0 interactively to explore the same safe admin facade: operator login, incident input, integrated walkthrough, HITL review, read-only data browser, offline dry-run, evaluation preview, capability map, full-system walkthrough, runtime records, and audit trace.

```powershell
python scripts/admin/01_admin_control_panel_v2.py
```

A non-interactive lifecycle run is also available:

```powershell
python scripts/admin/01_admin_control_panel_v2.py `
  --non-interactive `
  --operator Junjie `
  --admin-password demo-admin `
  --scenario "Shopping mall third-floor electrical room fire, heavy smoke, possible trapped people." `
  --review pending
```

Use the prototype showcase summary and registry for presentation planning:

```powershell
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

`--run integrated` executes one deterministic connected trace over the existing modules. It is safe by default: no automatic ingestion, no processed asset modification, no LLM unless explicitly allowed, and no real-world execution authorization.

Admin Control Panel v2.0 writes only runtime JSONL management records under `data/runtime/` when runtime writes are enabled; it does not write `data/processed/`, perform automatic knowledge ingestion, dispatch responders, or authorize real-world emergency execution.

Security-specific showcase:

```powershell
python scripts/showcase_secure_pipeline.py
```

This command demonstrates Crypto Auth, Key Management, the Audit Layer, and the secure pipeline wrapper. It is not the full research prototype showcase.

## Architecture

```mermaid
flowchart TD
    A["Scenario input"] --> B["Structured incident"]
    B --> C["Rule matching"]
    B --> D["Evidence retrieval"]
    B --> E["Dynamic State DB / Dynamic Tools"]
    C --> F["Risk / confidence assessment"]
    D --> F
    E --> F
    F --> G["Agent Brain"]
    G --> H["Evidence bundle / citation audit"]
    H --> I["Safety Checker / HITL"]
    I --> L["Deterministic final response"]
    L --> P["Final display / fallback"]
    L -. "optional briefing layer" .-> J["Constrained LLM briefing"]
    J --> K["Output Safety Checker"]
    K --> P

    Q["Admin Control Panel v2.0"] -. "operator / incident / runtime audit" .-> A
    M["Static Knowledge Refresh dry-run"] -. "candidate / review only; no auto ingestion" .-> C
    N["Crypto Auth / Audit / Key Management"] -. "supporting infrastructure" .-> I
    O["Scenario Matrix / Ablation"] -. "evaluation" .-> F
```

## Documentation

Start from [docs/README.md](docs/README.md).

Recommended reading path:

- [English overview](docs/en/00-overview.md)
- [English architecture](docs/en/01-architecture.md)
- [English demo guide](docs/en/05-demo-guide.md)
- [中文项目概览](docs/zh-CN/00-项目概览.md)
- [中文系统架构](docs/zh-CN/01-系统架构.md)
- [中文在线辅助决策流程](docs/zh-CN/03-Agent流程.md)
- [中文方法论整合与研究叙事](docs/zh-CN/09-方法论整合与研究叙事.md)
- [中文 Demo 控制面板与展示路线](docs/zh-CN/12-Demo控制面板与展示路线.md)
- [Prototype Admin Control Panel v2](docs/zh-CN/14-Prototype-Admin-Control-Panel-v2.md)
- [Prototype Demo v1 retrospective](docs/zh-CN/16-阶段性结束总结-Prototype-Demo-v1.md)
- [Next-stage plan: Full Capability Invocation](docs/zh-CN/17-下一阶段计划-Full-Capability-Invocation.md)

The Chinese methodology documents are the most complete current research narrative.

## Safety Boundary

This is a research prototype, not a production command system.

- `real_world_execution_allowed=False` is intentional.
- The system does not connect to real dispatch, BIM, GIS, IoT, sensor, or execution systems.
- Static Knowledge Refresh does not automatically ingest into 4A / 4B / 4C processed assets.
- The control panel does not modify processed assets by default.
- Integrated walkthrough does not modify processed assets and does not perform automatic ingestion.
- Admin Control Panel v2.0 only writes runtime JSONL management records; it does not modify processed assets or perform automatic ingestion.
- Admin HITL approval only changes demo workflow state; it does not confirm real-world field facts or authorize emergency execution.
- LLM output cannot create evidence IDs, add unsupported actions, override Safety Checker, bypass HITL, or authorize real-world execution.
- Full System Walkthrough is a bounded research-demo summary, not production orchestration.

## Development And Tests

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Run the focused entrypoint checks:

```powershell
python -m compileall scripts tests
python -m unittest tests/test_integrated_prototype_walkthrough.py
python -m unittest tests/test_admin_control_panel_v2.py
python -m unittest tests/test_script_entrypoints.py
python -m unittest tests/test_prototype_control_panel.py
```

Run the broader test suite:

```powershell
python -m unittest discover -s tests -v
```

Do not commit `.env`, `.demo_keys/`, private keys, API keys, generated audit logs, or runtime database artifacts. See [SECURITY.md](SECURITY.md).
