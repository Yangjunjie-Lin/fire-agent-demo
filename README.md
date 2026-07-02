# Fire Emergency Agent Demo

[中文说明](README.zh-CN.md) | English

Fire Emergency Agent Demo is a **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype for fire emergency decision support.

> Research demo only. This repository does not authorize real-world emergency execution.

## Current Status

The project has converged from separate demos into a safe-by-default research prototype. It combines static rules, GraphRAG-ready evidence, dynamic fireground state, risk / confidence assessment, Safety Checker / HITL, constrained LLM briefing, evaluation / ablation, and secure audit infrastructure.

Completed capability areas:

- Static Knowledge Refresh Orchestrator v1
- Dynamic REG / Dynamic State DB / Dynamic Tools
- Threshold-triggered event simulation
- Risk / confidence assessment with decision-readiness confidence
- Safety Checker / HITL
- Constrained LLM briefing and output safety
- Scenario Matrix + Ablation Evaluation
- GraphRAG-ready evidence traceability, evidence bundle, and citation audit
- Crypto Auth / Audit Layer / Key Management supporting infrastructure
- Prototype Demo Control Panel and safe-by-default showcase launcher
- Integrated Prototype Walkthrough v1

## Recommended Entrypoint

Use the integrated walkthrough for an executable end-to-end prototype trace:

```powershell
python scripts/showcase_prototype.py --run integrated
```

Use the prototype showcase summary and registry for presentation planning:

```powershell
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

`--run integrated` executes one deterministic connected trace over the existing modules. It is safe by default: no automatic ingestion, no processed asset modification, no LLM unless explicitly allowed, and no real-world execution authorization.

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

The Chinese methodology documents are the most complete current research narrative.

## Safety Boundary

This is a research prototype, not a production command system.

- `real_world_execution_allowed=False` is intentional.
- The system does not connect to real dispatch, BIM, GIS, IoT, sensor, or execution systems.
- Static Knowledge Refresh does not automatically ingest into 4A / 4B / 4C processed assets.
- The control panel does not modify processed assets by default.
- Integrated walkthrough does not modify processed assets and does not perform automatic ingestion.
- LLM output cannot create evidence IDs, add unsupported actions, override Safety Checker, bypass HITL, or authorize real-world execution.

## Development And Tests

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Run the focused entrypoint checks:

```powershell
python -m compileall scripts tests
python -m unittest tests/test_integrated_prototype_walkthrough.py
python -m unittest tests/test_script_entrypoints.py
python -m unittest tests/test_prototype_control_panel.py
```

Run the broader test suite:

```powershell
python -m unittest discover -s tests -v
```

Do not commit `.env`, `.demo_keys/`, private keys, API keys, generated audit logs, or runtime database artifacts. See [SECURITY.md](SECURITY.md).
