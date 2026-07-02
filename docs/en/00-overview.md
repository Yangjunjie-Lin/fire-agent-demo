# Overview

Fire Emergency Agent Demo is a **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype for fire emergency decision support.

It is not a production command system and does not authorize real-world emergency execution.

## Current Status

The current prototype combines:

- Static Knowledge Refresh Orchestrator v1
- Dynamic REG / Dynamic State DB / Dynamic Tools
- threshold-triggered event simulation
- risk / confidence assessment with decision-readiness confidence
- Safety Checker / HITL
- Constrained LLM briefing and output safety
- Scenario Matrix + Ablation Evaluation
- GraphRAG-ready evidence traceability, evidence bundle, and citation audit
- Crypto Auth / Audit Layer / Key Management supporting infrastructure
- Prototype Demo Control Panel and safe-by-default showcase launcher

## Recommended Showcase

Use the top-level prototype showcase:

```powershell
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

The launcher is safe by default. It does not perform automatic ingestion, does not modify processed assets, does not run LLM demos unless explicitly allowed, and does not authorize real-world execution.

The secure pipeline showcase remains available for the security wrapper:

```powershell
python scripts/showcase_secure_pipeline.py
```

## Safety Boundary

- Research prototype only.
- `real_world_execution_allowed=False` is intentional.
- No real dispatch, BIM, GIS, IoT, sensor, or execution integration.
- Static Knowledge Refresh does not automatically write 4A / 4B / 4C processed assets.
- The LLM does not create evidence IDs, add unsupported actions, override Safety Checker, bypass HITL, or authorize execution.

The Chinese methodology documents under `docs/zh-CN/` are the most complete current research narrative.
