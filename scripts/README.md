# Script Entrypoints

This directory is run-oriented. Scripts exist only to run core modules, run the integration layers, and run evaluation / ablation.

Git history is the archive. Historical demo entrypoints are not part of the current mainline.

## Current Mainline

```text
scripts/
├── README.md
├── run_scenario.py          # canonical one-click scenario entry
├── _core_pipeline.py        # deprecated compatibility shim
├── admin/
│   └── 01_admin_control_panel_v2.py   # display walkthrough (not experiment entry)
├── modules/
├── integration/             # legacy-compatible layer scripts
├── training/                # SFT data + readiness (no GPU train this round)
└── evaluation/
```

## 0. Canonical Scenario Entrypoint

Allows only `full_system` and true causal re-execution methods. Diagnostic baselines go through `scripts/evaluation/fireagent_bench/compare_methods.py` (or `run_fireagent_bench.py`). Persistence is always `false` (no `--no-persist` / `--allow-runtime-write`). `--evaluate` only with `--dataset` or `--case-file` (canonical `validate_case` rows; no separate `--gold`).

Scenario inference:

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --full
```

Benchmark evaluation:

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

Uses `fire_agent_demo.pipeline.run_full_pipeline` directly. Defaults: input/agent LLM off, no persist, inference-only unless `--evaluate` on canonical cases.

Training CLIs live under `scripts/training/` (infrastructure ready; no model download / GPU train this round). Formal freeze:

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

Formal freeze requires a clean committed HEAD that is not behind `main`.

## 1. Module Scripts

Use these to run one architecture module and check its input / output contract.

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

Module demo entrypoints stay directly under `scripts/modules/` and use numeric ordering. Do not create per-module demo folders there.

Each module script should output structured JSON with module identity, input summary, output summary, status, errors, and integration readiness.

## 2. Three-layer Integration Scripts

The static-refresh module owns the complete offline lifecycle. A normal approval
promotes approved evidence and rebuilds the KG automatically:

```powershell
python scripts/modules/02_run_static_knowledge_refresh.py approve --candidate-id UPD_xxx --reviewer Junjie
```

To rerun all previously approved sources, use the same module:

```powershell
python scripts/modules/02_run_static_knowledge_refresh.py process-approved --confirm-promote --reviewer Junjie
```

Without `--confirm-promote`, `process-approved` writes only rebuildable interim
evidence and KG candidates. The source approval permits ingestion, while
generated triples retain `review_status=candidate` until relation-level review.

## 3. Three-layer Integration Scripts

Use these to validate the current architecture layers.

```powershell
python scripts/integration/01_run_layer1_module_validation.py
python scripts/integration/02_run_layer2_cross_module_integration.py
python scripts/integration/03_run_layer3_full_pipeline.py --scenario "sample scenario"
```

Layer meanings:

```text
Layer 1: module-level validation
Layer 2: cross-module input/output integration
Layer 3: full scenario or dataset pipeline
```

Dataset mode:

```powershell
python scripts/integration/03_run_layer3_full_pipeline.py --dataset data/evaluation/scenario_matrix_v1.jsonl --limit 10
```

## 4. Evaluation Scripts

Use these to test whether the method works across scenarios and ablations.

Root-level scripts are cross-module or large-scale evaluations:

```powershell
python scripts/evaluation/01_run_scenario_matrix.py
python scripts/evaluation/02_run_ablation.py
python scripts/evaluation/03_export_evaluation_report.py
```

Module-specific evaluation scripts live under their own folder. Current example:

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off --show-cases
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode mock --no-write
```

Evaluation is centered on the research question:

```text
Does Rule-Evidence-State Fusion with Safety-Constrained Agent improve reliability, safety, and explainability?
```

Expected cross-module metrics include:

```text
rule_hit_rate
evidence_coverage
citation_coverage
risk_accuracy
unsafe_action_block_rate
hitl_trigger_correctness
unsupported_recommendation_rate
```

## 5. Admin Entrypoint

The admin control panel is kept as a presentation and orchestration entrypoint:

```powershell
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

It is not the organizing principle for scripts.

## Boundary

Local research pipeline execution is allowed. External operational use is disabled.

Allowed:

```text
local module execution
local integration execution
scenario matrix runs
ablation runs
local evaluation outputs
```

Disabled by design:

```text
external operational use
automatic unreviewed overwrite of stable processed assets
LLM final decision-making
```
