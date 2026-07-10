# Fire Emergency Agent Research Prototype

[中文说明](README.zh-CN.md) | English

This project is a **Rule-Evidence-State Fusion with AI Semantic Adapter, SAFE-Router, and Safety-Constrained Agent** research prototype for fire emergency decision support.

> Research use only. This repository does not authorize real-world operational use, field-device control, or autonomous emergency response.

## One-line Methodology

```text
AI Semantic Adapter / SAFE-Router Stage-1 input normalization
+ optional input LLM interpreter + 4B-backed signal profile
+ deterministic SAFE-Router + rule-evidence-state fusion + safety-constrained LLM briefing
```

The core idea is that fire emergency decision support should not rely only on unconstrained LLM judgment or static rules. The system combines controlled natural-language normalization, deterministic supervisor routing, controlled static knowledge refresh, rules, traceable evidence, dynamic state, risk assessment, Safety Checker, HITL, and final gated briefing into an auditable and testable pipeline.

## Current Mainline (route-first; implemented)

```text
Scenario Input
→ AI Semantic Adapter / SAFE-Router Stage-1
  → optional input LLM interpreter off / mock / api
  → input consistency checker
  → 4A/4B corpus signal profiles (routing signals only; not formal retrieval)
→ Incident Parsing Only
→ SAFE-Router Stage 2-5 executable plan (selected_tools gates module calls)
→ Selected modules only
  → 4A Rule Evidence Layer (if selected)
  → 4B Knowledge Evidence Layer / GraphRAG-style retrieval (if selected)
  → 4C Dynamic State (if selected; no default-mock fallback when skipped)
→ Risk Assessment: Severity + Confidence
→ LLM-primary Constrained Evidence Reasoning (+ provenance manifest)
→ Safety Checker
→ HITL Gate
→ Natural Language Composition
→ Final Gated Briefing
→ Evaluation Record
```

Interop protocol for external baselines: `docs/en/evaluation/fireagent_bench/firebench_interop_v1.md` (`firebench-interop-v1`).
Readiness gate: `docs/en/evaluation/fireagent_bench/top_tier_readiness_gate.md`.

The AI Semantic Adapter is the current SAFE-Router Stage-1. It runs before deterministic behavior parsing so messy or colloquial input is normalized before deterministic semantic cutting occurs. It can produce normalized scenario text, advisory feature suggestions, evidence query terms, ambiguity notes, LLM input interpretation, consistency checks, and a 4B evidence signal profile. It cannot decide required tools, HITL level, degraded mode, or final routing.

SAFE-Router Stage 2-5 remains the deterministic policy kernel. The Stage-1 LLM input interpreter can only propose normalized text and must pass the consistency checker. It cannot override deterministic fields or make routing decisions.

## AI-call Boundary

For one full scenario pipeline, the current intended API-call count is:

```text
AI Semantic Adapter / SAFE-Router Stage-1 input LLM: 0 by default; up to 1 per scenario with `--input-llm-mode api`
SAFE-Router policy kernel: 0
4A / 4B / 4C / Risk: 0
LLM-primary Agent Brain: up to 1, only when LLM config is available
Safety Checker / HITL / Composer: 0
```

SAFE-Router 300-case evaluation remains router-only by default and does not call an AI API. `--input-llm-mode mock` runs the reproducible pre-behavior Stage-1 LLM mock; `--input-llm-mode api` is only for explicit real-API probing.

## SAFE-Router Large-sample Evaluation Branch

This branch expands the SAFE-Router module-level reference set to **300 human-authored routing cases**.

```text
case_count = 300
category_count = 20
cases_per_category = 15
```

The benchmark is stored at:

```text
tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl
```

The evaluator derives `case_count` from the number of non-empty JSONL rows. Tests also derive expected case counts from the same file, so future reference-set expansion should not require hard-coded test-constant edits.

Baseline and ablation design:

```text
proposed:
SAFE-Router

baselines:
fixed_all_tools
minimal_keyword_router
legacy_query_router

ablations:
SAFE-Router_ablation_no_input_normalization
SAFE-Router_ablation_no_scenario_classification
SAFE-Router_ablation_no_risk_tagging
SAFE-Router_ablation_no_evidence_requirement_detection
SAFE-Router_ablation_no_module_routing_policy
```

The SAFE-Router evaluator uses a lightweight router-only evaluation payload and does not run the full downstream evidence retrieval / dynamic tools path for each reference case.

Current three-state rerun:

| State | feature_accuracy | scenario_tool_f1 | required_decision_f1 | failed_cases |
| --- | ---: | ---: | ---: | ---: |
| no 4B profile + LLM off | 0.9941 | 0.994 | 0.994 | 9 / 300 |
| current 4B profile + LLM off | 1.000 | 1.000 | 1.000 | 0 / 300 |
| current 4B profile + Stage-1 LLM mock before behavior parser | 1.000 | 1.000 | 1.000 | 0 / 300 |

## Core Method

```text
Controlled Static Knowledge Refresh / Scrapy-based Update Pipeline
+ Static Knowledge / KG / GraphRAG-ready Evidence
+ AI Semantic Adapter / SAFE-Router Stage-1 for pre-parser semantic normalization
+ SAFE-Router Stage 2-5 / deterministic supervisor policy kernel
+ Action-level GraphRAG Evidence Traceability
+ Dynamic REG / Event-driven Dynamic State
+ Rule-Evidence-State Fusion Risk Assessment
+ LLM-primary Safety-Constrained Agent / HITL
+ Bounded Final Briefing
+ Evaluation / Baseline / Ablation
```

## Current Code Mapping

```text
scripts/_core_pipeline.py                         current full-pipeline glue
src/fire_agent_demo/agent/semantic_adapter.py     AI Semantic Adapter / SAFE-Router Stage-1
src/fire_agent_demo/safe_router/orchestrator.py   SAFE-Router modular orchestrator
src/fire_agent_demo/safe_router/*.py              Stage-1/2/3/4/5 submodules
src/fire_agent_demo/agent/supervisor.py           SAFE-Router compatibility export
src/fire_agent_demo/agent/llm_brain.py            optional LLM-primary analysis layer
scripts/modules/                                  module-level review entrypoints
scripts/integration/                              integration entrypoints
scripts/evaluation/                               evaluation / ablation entrypoints
tests/evaluation/data/brain_router/               SAFE-Router reference benchmark
```

The `admin` entrypoint may remain as a presentation / orchestration tool, but it is no longer the organizing center for scripts and tests.

## Run Commands

### 1. SAFE-Router Evaluation

```powershell
python -m unittest discover tests/modules/brain_router -v
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode mock --no-write
```

Use `--show-cases` only when detailed case-level output is needed. For large reference sets, redirect the output:

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off --show-cases > safe_router_eval_verbose.json
```

### 2. Module Runs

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

### 3. Canonical Scenario Entrypoint (recommended)

`scripts/run_scenario.py` is the one-click research entry. It allows only `full_system` and true causal re-execution methods. Diagnostic baselines (`llm_only`, `rag_only`, `rule_only`, fixed routers, trace interventions) use `compare_methods.py` / `run_fireagent_bench.py`. Persistence is always off (`allow_persist=false`); there is no `--no-persist` / `--allow-runtime-write`. `--evaluate` requires `--dataset` or `--case-file` with full canonical cases (`validate_case`); the dataset itself carries Gold — do not pass `--gold`.

Scenario inference:

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --full
```

Benchmark evaluation (canonical cases; no `--gold`):

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json
```

Baseline / diagnostic:

```bash
python scripts/evaluation/fireagent_bench/compare_methods.py \
  --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl \
  --llm-mode mock
```

This project does not train or fine-tune foundation language models. LLM APIs are used only as constrained inference components; optimization focuses on resource enrichment, system weight and threshold calibration, ablation, and benchmark-driven evaluation.

Formal artifact freeze requires a clean committed HEAD that is not behind `main`:

```bash
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --preflight-only \
  --require-clean-start

python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --require-clean-start \
  --verify-deterministic
```

Defaults for `run_scenario.py`: `input_llm_mode=off`, `agent_llm_mode=off`, no persist, `real_world_execution_allowed=false`, inference-only unless `--evaluate` on canonical cases.

### 4. Three-layer Integration (legacy-compatible)

```powershell
python scripts/integration/01_run_layer1_module_validation.py
python scripts/integration/02_run_layer2_cross_module_integration.py
python scripts/integration/03_run_layer3_full_pipeline.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
```

`03_run_layer3_full_pipeline.py` is a **legacy-compatible integration entrypoint**. Prefer `scripts/run_scenario.py` for experiments.

Dataset mode (legacy):

```powershell
python scripts/integration/03_run_layer3_full_pipeline.py --dataset data/evaluation/scenario_matrix_v1.jsonl --limit 10
```

### 5. General Evaluation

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
- [AI Semantic Adapter design note](docs/zh-CN/专项突破日志/04-AI-Semantic-Adapter.md)
- [Methodology and research narrative](docs/zh-CN/02-方法论与研究叙事.md)
- [Innovation points and module mapping](docs/zh-CN/03-创新点与模块映射.md)
- [Run, test, and next-stage plan](docs/zh-CN/04-运行测试与下一步计划.md)
- [Reproducibility / freeze](docs/en/evaluation/fireagent_bench/reproducibility.md)
- [Top-tier readiness gate](docs/en/evaluation/fireagent_bench/top_tier_readiness_gate.md)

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
AI Semantic Adapter final routing authority
unreviewed overwrite of stable processed assets
```

Core principle:

```text
AI may assist semantic normalization.
SAFE-Router decides routing under explicit policy.
Stage-1 LLM input interpretation can only normalize input text and must pass consistency checking.
Evidence claims must be grounded by retrieved evidence.
Final briefing remains safety-gated and non-operational.
```

## Next Stage

The immediate next stage is to keep SAFE-Router 300-case evaluation stable, retain the 4B evidence signal profile in the mainline, and add a separate messy-input benchmark for Stage-1 LLM normalization.
