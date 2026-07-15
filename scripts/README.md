# Script Entrypoints

Run-oriented scripts for modules, integration validation, evaluation, and demos. Git history is the archive for removed entrypoints.

```text
scripts/
├── run_scenario.py          # canonical one-click scenario entry
├── admin/
├── modules/
├── integration/             # Layer 1 module + Layer 2 cross-module
└── evaluation/
    ├── fireagent_bench/     # benchmark + artifact freeze + resource experiments
    ├── brain_router/        # SAFE-Router module eval
    ├── full_pipeline/       # e2e / ablation helpers
    ├── interop/             # firebench-interop-v1
    └── archive/legacy_architecture/  # archived; not mainline
```

## 0. Canonical Scenario Entry

Allows only `full_system` and true causal re-execution methods. Diagnostic baselines use `compare_methods.py` / `run_fireagent_bench.py`. Persistence is always `false`. `--evaluate` only with `--dataset` or `--case-file` (canonical `validate_case` rows; no separate `--gold`).

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --resource-config configs/resources/default_v1.yaml \
  --runtime-config configs/runtime/default_v1.yaml \
  --full
```

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --resource-config configs/resources/default_v1.yaml \
  --runtime-config configs/runtime/default_v1.yaml \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json
```

Uses `PipelineSupervisor` via `scenario_runner`; the Supervisor invokes the pure business `run_full_pipeline`. Default Agent Brain mode is `deterministic`, persistence is disabled, and runs are inference-only unless `--evaluate`. Optional `--resource-config` / `--runtime-config` use the defaults under `configs/resources/` and `configs/runtime/`.

This project does not train or fine-tune foundation language models. LLM APIs are inference-only.

## 1. Module Review Entrypoints

```powershell
python scripts/modules/01_run_offline_knowledge_foundation.py
python scripts/modules/02_run_static_knowledge_refresh.py
python scripts/modules/03_run_safe_router.py
python scripts/modules/04_run_kg_graphrag_evidence.py
python scripts/modules/05_run_dynamic_state.py
python scripts/modules/06_run_rule_evidence_state_fusion.py
python scripts/modules/07_run_safety_hitl_llm_boundary.py
python scripts/modules/08_run_deterministic_composer.py
```

Static refresh approval / rebuild stays on module 02:

```powershell
python scripts/modules/02_run_static_knowledge_refresh.py approve --candidate-id UPD_xxx --reviewer junjie
python scripts/modules/02_run_static_knowledge_refresh.py process-approved --confirm-promote --reviewer junjie
```

## 2. Integration Validation

```text
Layer 1 = module-level validation
Layer 2 = cross-module input/output integration
Full    = scripts/run_scenario.py
```

```powershell
python scripts/integration/01_run_layer1_module_validation.py
python scripts/integration/02_run_layer2_cross_module_integration.py
python scripts/run_scenario.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
```

## 3. FireAgent-Bench Evaluation

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json

python scripts/evaluation/fireagent_bench/compare_methods.py \
  --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl \
  --agent-brain-mode llm_mock
```

SAFE-Router module-level (300-case reference):

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py
```

## 3b. Resource Experiment Runner

Formal large-scale resource experiments (evaluation control plane). Defaults: `workers=1`, `agent_brain_mode=deterministic`, no paid APIs. Docs: [`docs/en/07-resource-configuration-and-large-scale-experiments.md`](../docs/en/07-resource-configuration-and-large-scale-experiments.md).

Fixed semantics:

- `default_v1` = development unreviewed; `formal_reviewed_v1` = approved-only (may fail until resources are reviewed).
- Warmup **copies** first N unique cases; does **not** shrink the formal dataset.
- Repetitions keyed by `execution_id` (`formal::<case_id>::rep_<n>`).
- Ablation records parent + **effective** resource SHA.
- Resume skips by `execution_id`; SHA / repetitions / warmup mismatch refuses resume.

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --resource-config configs/resources/default_v1.yaml \
  --runtime-config configs/runtime/default_v1.yaml \
  --full

python scripts/evaluation/fireagent_bench/run_resource_experiment.py \
  --config configs/experiments/resource_benchmark_v1.yaml

python scripts/evaluation/fireagent_bench/run_resource_experiment.py \
  --config configs/experiments/resource_benchmark_v1.yaml \
  --shard-count 4 \
  --shard-index 0

python scripts/evaluation/fireagent_bench/run_resource_experiment.py \
  --config configs/experiments/resource_benchmark_v1.yaml \
  --resume

# Large-scale readiness (development vs formal flags)
python scripts/evaluation/fireagent_bench/check_large_scale_readiness.py \
  --config configs/experiments/resource_benchmark_v1.yaml

python scripts/evaluation/fireagent_bench/run_large_scale_readiness_smoke.py

python scripts/evaluation/fireagent_bench/compare_resource_bundles.py \
  --runs \
    outputs/resource_experiments/resource_v1/RUN_ID \
    outputs/resource_experiments/resource_v2/RUN_ID \
  --output outputs/resource_experiments/comparisons/resource_v1_vs_v2
```

## 4. External Interop

Neutral protocol: `docs/en/evaluation/fireagent_bench/firebench_interop_v1.md`.

```powershell
python scripts/evaluation/interop/reproduce_controlled_comparison.py --mode formal --model-id mock_offline ...
```

`legacy_internal_aggregate` is an **internal** aggregate only. Do not treat it as an external generalization set.

## 5. Artifact Reproduction

Canonical freeze entry only:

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

Requires a clean committed HEAD that is not behind `main`. `paper_v1.yaml` has `resource_experiment_required: false` until formal resource paper evidence is frozen; re-validate any committed `test_status` on clean HEAD.

## 6. Admin Presentation

Display / walkthrough only — not the experiment entry:

```powershell
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

## 7. Deprecated Entrypoints Removed

These paths are no longer part of the active mainline (do not restore for docs or demos):

```text
# removed: scripts/_core_pipeline.py
# removed: scripts/integration/03_run_layer3_full_pipeline.py
# removed: scripts/evaluation/01_run_scenario_matrix.py
# removed: scripts/evaluation/02_run_ablation.py
# removed: scripts/evaluation/03_export_evaluation_report.py
# removed: scripts/evaluation/reproduce_paper_artifacts.py  (root wrapper)
# removed: run_external_holdout_test.py
# removed: src/fire_agent_demo/agent/semantic_adapter.py
# removed: src/fire_agent_demo/agent/supervisor.py
# removed: src/fire_agent_demo/safe_router/semantic_adapter.py
# removed: src/fire_agent_demo/safe_router/llm_input_interpreter.py
# removed: src/fire_agent_demo/llm/briefing_generator.py
# removed: scripts/modules/08_run_llm_briefing.py
```

## Boundary

Local research execution is allowed. External operational use is disabled. `real_world_execution_allowed=false`.
