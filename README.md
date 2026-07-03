# Fire Emergency Agent Research Prototype

[中文说明](README.zh-CN.md) | English

This project is a **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype for fire emergency decision support.

> Research use only. This repository does not authorize real-world operational use.

## Current Mainline

The project has been refocused from many small demos into a run-oriented research pipeline:

```text
core module execution → three-layer integration → scenario evaluation → ablation → evaluation report
```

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
+ Dynamic REG / Dynamic State
+ Rule-Evidence-State Fusion
+ Safety-Constrained Agent / HITL
+ Evaluation / Ablation
```

The research question is whether combining rules, evidence, dynamic state, and safety boundaries can improve risk judgment, evidence coverage, unsafe action blocking, HITL triggering, and explainability in fire emergency decision support.

## Run Commands

### 1. Module Runs

```powershell
python scripts/modules/01_run_offline_knowledge_foundation.py
python scripts/modules/02_run_static_knowledge_refresh.py
python scripts/modules/03_run_kg_graphrag_evidence.py
python scripts/modules/04_run_dynamic_state.py
python scripts/modules/05_run_rule_evidence_state_fusion.py
python scripts/modules/06_run_safety_hitl_llm_boundary.py
python scripts/modules/07_run_llm_briefing.py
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
```

## Tests

```powershell
python -m compileall src scripts tests
python -m unittest discover tests/modules -v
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

## Boundary

Allowed:

```text
local module execution
local integration execution
local scenario matrix evaluation
local ablation evaluation
local evaluation report generation
```

Not allowed:

```text
external operational use
field-device control
LLM final decision-making
unreviewed overwrite of stable processed assets
```

Core principle:

```text
research pipeline execution enabled
external operational execution disabled
```

## Next Stage

The next stage is not to add more demos. It is:

```text
Evaluation-driven Module Repair and Dataset Validation
```

Priorities:

1. Ensure all module scripts use `scripts/_core_pipeline.py` directly or indirectly.
2. Run Layer 3 on one scenario.
3. Run dataset mode.
4. Run scenario matrix evaluation.
5. Run ablation.
6. Repair modules based on evaluation failures.
7. Export an evaluation report after results become meaningful.
