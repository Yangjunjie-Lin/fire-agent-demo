# Fire Emergency Agent Research Prototype

[中文说明](README.zh-CN.md) | English

This project is a **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype for fire emergency decision support.

> Research use only. This repository does not authorize real-world operational use.

## Current Mainline

The project is now in the **Online Demo Mainline Enhancement with Supervisor Agent** stage.

The current online mainline is:

```text
Scenario Input
→ SAFE-Router / Safety-Aware Fire Emergency Router
→ Stage 1 Input Understanding
→ 4A Rule Filtering
→ 4B Evidence Grounding / GraphRAG-ready Evidence
→ 4C Dynamic State
→ Risk Assessment
→ Stage 2 LLM-primary Constrained Evidence Reasoning
→ Safety Checker
→ HITL Gate
→ Stage 3 Natural Language Composition
→ Final Gated Briefing
```

The SAFE-Router module is treated as frozen for the current phase: it is used as a safety-aware routing and audit layer, not as a new final decision-making brain.

Main entrypoints:

```text
scripts/_core_pipeline.py
scripts/modules/
scripts/integration/
scripts/evaluation/
```

Test entrypoints:

```text
tests/modules/
tests/integration/
tests/evaluation/
```

The `admin` entrypoint may remain as a presentation / orchestration tool, but it is no longer the organizing center for scripts and tests.

## Core Method

```text
Static Knowledge / KG / GraphRAG-ready Evidence
+ SAFE-Router / Supervisor Agent Brain
+ Dynamic REG / Dynamic State
+ Rule-Evidence-State Fusion
+ LLM-primary Safety-Constrained Agent / HITL
+ Evaluation / Ablation
```

The research question is whether combining rules, evidence, dynamic state, supervisor routing, and safety boundaries can improve risk judgment, evidence coverage, unsafe action blocking, HITL triggering, and explainability in fire emergency decision support.

## Run Commands

### 1. Module Runs

```powershell
python scripts/modules/01_run_offline_knowledge_foundation.py
python scripts/modules/02_run_static_knowledge_refresh.py
python scripts/modules/03_run_safe_router.py
python scripts/modules/04_run_kg_graphrag_evidence.py
python scripts/modules/05_run_dynamic_state.py
python scripts/modules/06_run_rule_evidence_state_fusion.py
python scripts/modules/07_run_safety_hitl_llm_boundary.py
python scripts/modules/08_run_llm_briefing.py
```

### 2. Three-layer Integration

```powershell
python scripts/integration/01_run_layer1_module_validation.py
python scripts/integration/02_run_layer2_cross_module_integration.py
python scripts/integration/03_run_layer3_full_pipeline.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
```

Dataset mode:

```powershell
python scripts/integration/03_run_layer3_full_pipeline.py --dataset data/evaluation/scenario_matrix_v1.jsonl --limit 10
```

### 3. Evaluation

```powershell
python scripts/evaluation/01_run_scenario_matrix.py
python scripts/evaluation/02_run_ablation.py
python scripts/evaluation/03_export_evaluation_report.py
python scripts/evaluation/brain_router/eval_safe_router.py --show-cases
```

## Tests

```powershell
python -m compileall src scripts tests
python -m unittest discover tests/modules -v
python -m unittest discover tests/modules/brain_router -v
python -m unittest discover tests/integration -v
python -m unittest discover tests/evaluation -v
python -m unittest discover tests -v
```

## Documentation

Start from the Chinese documentation index:

- [docs/zh-CN/README.md](docs/zh-CN/README.md)
- [Project overview](docs/zh-CN/00-项目概览.md)
- [Architecture](docs/zh-CN/01-系统架构.md)
- [Methodology and innovation points](docs/zh-CN/02-方法论与创新点.md)
- [Run, test, and next-stage plan](docs/zh-CN/03-运行测试与下一步计划.md)
- [Specialized breakthrough logs](docs/zh-CN/专项突破日志/README.md)

## Boundary

Allowed:

```text
local module execution
local integration execution
local scenario matrix evaluation
module-specific SAFE-Router evaluation
local ablation evaluation
local evaluation report generation
```

Not allowed:

```text
external operational use
field-device control
LLM final decision-making
SAFE-Router final decision-making
unreviewed overwrite of stable processed assets
```

Core principle:

```text
research pipeline execution enabled
external operational execution disabled
```

## Next Stage

The next stage is not to add more demos or rewrite the frozen SAFE-Router module. It is:

```text
Online Demo Mainline Enhancement with SAFE-Router-enabled Supervisor Trace
```

Priorities:

1. Keep SAFE-Router frozen as the supervisor routing layer.
2. Run the module, integration, and evaluation commands locally.
3. Surface `supervisor_plan` clearly in the online demo report.
4. Improve evidence-action binding and citation/provenance display.
5. Improve dynamic-state freshness and confidence display.
6. Keep Safety Checker, HITL, and final gate explicit in the final briefing.
7. Use scenario matrix and ablation to validate module contribution.
