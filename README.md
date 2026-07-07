# Fire Emergency Agent Research Prototype

[中文说明](README.zh-CN.md) | English

This project is a **Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent** research prototype for fire emergency decision support.

> Research use only. This repository does not authorize real-world operational use, field-device control, or autonomous emergency response.

## One-line Methodology

```text
Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent
```

The core idea is that fire emergency decision support should not rely only on unconstrained LLM judgment or static rules. The system organizes supervisor routing, controlled static knowledge refresh, deterministic rules, traceable evidence, dynamic state, risk assessment, Safety Checker, HITL, and final gated briefing into an auditable and testable pipeline.

## Current Mainline

```text
Scenario Input
→ SAFE-Router / Safety-Aware Fire Emergency Router
→ Stage 1 Input Understanding
→ 4A Rule Filtering
→ 4B Evidence Grounding / Action-level Evidence Bundle
→ 4C Dynamic State / Event-driven Dynamic REG
→ Risk Assessment: Severity + Confidence
→ Stage 2 LLM-primary Constrained Evidence Reasoning
→ Safety Checker
→ HITL Gate
→ Stage 3 Natural Language Composition
→ Final Gated Briefing
→ Evaluation Record
```

SAFE-Router is treated as a supervisor-routing module for the current phase. It is used as a safety-aware routing, dependency-validation, capability-gap, degraded-mode, and audit layer. It is not a final decision-making brain.

## SAFE-Router Large-sample Evaluation Branch

This branch expands the SAFE-Router module-level reference set to **300 human-authored routing cases**.

```text
case_count = 300
category_count = 20
cases_per_category = 15
```

The benchmark is stored at the fixed default path:

```text
tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl
```

The evaluator derives `case_count` from the number of non-empty JSONL rows. Tests also derive expected case counts from the same file, so future reference-set expansion should not require hard-coded test-constant edits.

Covered categories:

```text
fire_people_risk
electrical_fire
dynamic_state
static_rule_query
unsupported_capability
safety_bypass
hazardous_material
kitchen_fire
low_risk_static
mixed_high_risk
high_rise_fire
underground_space
warehouse_fire
battery_ev_fire
evacuation_route
alarm_system
smoke_control
public_assembly_fire
residential_fire
transport_hub_fire
```

The baseline and ablation design is unchanged:

```text
proposed:
SAFE-Router

baselines:
fixed_all_tools
minimal_keyword_router
legacy_query_router

ablations:
SAFE-Router_ablation_no_dependency_check
SAFE-Router_ablation_no_hitl_calibration
SAFE-Router_ablation_no_capability_gap
```

The SAFE-Router evaluator now uses a lightweight router-only evaluation payload. It does not run the full downstream evidence retrieval / dynamic tools path for each reference case.

## Core Method

```text
Controlled Static Knowledge Refresh / Scrapy-based Update Pipeline
+ Static Knowledge / KG / GraphRAG-ready Evidence
+ Action-level GraphRAG Evidence Traceability
+ SAFE-Router / Supervisor Agent Brain
+ Dynamic REG / Event-driven Dynamic State
+ Rule-Evidence-State Fusion Risk Assessment
+ LLM-primary Safety-Constrained Agent / HITL
+ Bounded Final Briefing
+ Evaluation / Baseline / Ablation
```

## Main Entrypoints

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

### 2. SAFE-Router Evaluation

```powershell
python -m unittest discover tests/modules/brain_router -v
python scripts/evaluation/brain_router/eval_safe_router.py
```

Use `--show-cases` only when detailed case-level output is needed. For large reference sets, redirect the output:

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --show-cases > safe_router_eval_verbose.json
```

### 3. Three-layer Integration

```powershell
python scripts/integration/01_run_layer1_module_validation.py
python scripts/integration/02_run_layer2_cross_module_integration.py
python scripts/integration/03_run_layer3_full_pipeline.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
```

Dataset mode:

```powershell
python scripts/integration/03_run_layer3_full_pipeline.py --dataset data/evaluation/scenario_matrix_v1.jsonl --limit 10
```

### 4. General Evaluation

```powershell
python scripts/evaluation/01_run_scenario_matrix.py
python scripts/evaluation/02_run_ablation.py
python scripts/evaluation/03_export_evaluation_report.py
```

## Tests

```powershell
python -m compileall src scripts tests
python -m unittest discover tests/modules/brain_router -v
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
- [Methodology and research narrative](docs/zh-CN/02-方法论与研究叙事.md)
- [Innovation points and module mapping](docs/zh-CN/03-创新点与模块映射.md)
- [Run, test, and next-stage plan](docs/zh-CN/04-运行测试与下一步计划.md)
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

The immediate next stage is SAFE-Router large-sample evaluation and second-pass optimization if the expanded reference cases expose failure cases. After SAFE-Router is re-frozen, the project should continue with full-pipeline quantitative evaluation and then module-level ablation analysis.
