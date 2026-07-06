# Fire Emergency Agent Research Prototype

[中文说明](README.zh-CN.md) | English

This project is a **Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent** research prototype for fire emergency decision support.

> Research use only. This repository does not authorize real-world operational use, field-device control, or autonomous emergency response.

## One-line Methodology

```text
Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent
```

The core idea is that fire emergency decision support should not rely only on unconstrained LLM judgment or static rules. The system organizes supervisor routing, deterministic rules, traceable evidence, dynamic state, risk assessment, Safety Checker, HITL, and final gated briefing into an auditable and testable pipeline.

## Current Mainline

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
→ Evaluation Record
```

SAFE-Router is now treated as a **frozen supervisor-routing module** for the current phase. It is used as a safety-aware routing, dependency-validation, capability-gap, and audit layer. It is not a final decision-making brain.

## SAFE-Router Freeze Status

SAFE-Router has been frozen after module-level reference evaluation, baseline comparison, and targeted ablation testing.

Current SAFE-Router evaluation:

```text
case_count = 30
failed_cases = []
scenario_tool_precision = 1.0
scenario_tool_recall = 1.0
scenario_tool_f1 = 1.0
scenario_over_routing_rate = 0.0
required_routing_decision_precision = 1.0
required_routing_decision_recall = 1.0
required_routing_decision_f1 = 1.0
missing_hitl_rate = 0.0
unnecessary_hitl_rate = 0.0
dependency_pass_rate = 1.0
capability_gap_pass_rate = 1.0
explainability_score = 1.0
```

The evaluation compares SAFE-Router against:

```text
Method 0: fixed_all_tools
Method 1: minimal_keyword_router
Method 2: legacy_query_router
Method 3: SAFE-Router ablation family
```

The ablation family contains:

```text
SAFE-Router_ablation_no_dependency_check
SAFE-Router_ablation_no_hitl_calibration
SAFE-Router_ablation_no_capability_gap
```

Interpretation: SAFE-Router is frozen as the current supervisor layer. Future work should improve downstream evidence grounding, dynamic-state display, safety/HITL presentation, final briefing, and broader scenario-matrix evaluation rather than continuing to tune the SAFE-Router routing policy.

## Core Method

```text
Static Knowledge / KG / GraphRAG-ready Evidence
+ SAFE-Router / Supervisor Agent Brain
+ Dynamic REG / Dynamic State
+ Rule-Evidence-State Fusion Risk Assessment
+ LLM-primary Safety-Constrained Agent / HITL
+ Bounded Final Briefing
+ Evaluation / Baseline / Ablation
```

The research question is whether combining rules, evidence, dynamic state, supervisor routing, and safety boundaries can improve risk judgment, evidence coverage, unsafe action blocking, HITL triggering, and explainability in fire emergency decision support.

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
7. Use scenario matrix and ablation to validate downstream module contribution.
