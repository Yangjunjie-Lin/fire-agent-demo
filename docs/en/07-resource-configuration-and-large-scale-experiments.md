# Resource Configuration and Large-Scale Experiments

Formal experiment infrastructure. The online architecture source of truth remains [`../zh-CN/01-系统架构.md`](../zh-CN/01-系统架构.md). This document covers only the **evaluation control plane after Evaluation Record** — not new online decision modules.

This project does not train or fine-tune foundation language models. LLM APIs are constrained inference only. Optimization focuses on resource enrichment, weight/threshold calibration, resource ablation, and benchmark-driven evaluation. `real_world_execution_allowed=false`.

## 1. Placement

```text
Online mainline (unchanged)
  Scenario → SAFE-Router → 4A/4B/4C → Risk → Agent → Safety/HITL → Final Gate
  → Evaluation Record

Experiment control plane (this doc)
  Resource Bundle + Runtime Config
  → Large-scale Runner (sharding / resume)
  → Experiment Registry + Performance Metrics
  → Resource Comparison / Ablation / Report
```

| Component | Role |
| --- | --- |
| Resource Bundle | `configs/resources/*.yaml`; pins 4A rules, 4B evidence/KG, 4C policy; fingerprint `resource_bundle_sha256` |
| Runtime Config | `configs/runtime/*.yaml`; top-k, risk weights, thresholds; fingerprint `runtime_config_sha256` |
| Large-scale Runner | `run_resource_experiment.py`; batch execute, score, write artifacts |
| Experiment Registry | Experiment manifest / environment / dataset·resource·runtime SHAs |
| Performance Metrics | Real `latency_ms`, per-module latency, throughput; cold vs warm cache |
| Resource Comparison | `compare_resource_bundles.py`; paired comparison under same dataset / runtime / method |

Interactive entry: `scripts/run_scenario.py`. Formal large-scale entry: `run_resource_experiment.py`. Both share the same Resource Bundle and Runtime Config loaders.

## 2. Defaults

| Kind | Default path |
| --- | --- |
| Resource Bundle | `configs/resources/default_v1.yaml` |
| Runtime Config | `configs/runtime/default_v1.yaml` |
| Large-scale experiment | `configs/experiments/resource_benchmark_v1.yaml` |

`run_scenario.py` and `run_fireagent_bench.py` both accept `--resource-config` and `--runtime-config`.

## 3. Canonical commands

### Single scenario

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --resource-config configs/resources/default_v1.yaml \
  --runtime-config configs/runtime/default_v1.yaml \
  --full
```

### Scenario + 4C

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --resource-config configs/resources/default_v1.yaml \
  --runtime-config configs/runtime/default_v1.yaml \
  --dynamic-state-json data/examples/dynamic_state.json
```

### Large-scale experiment

```bash
python scripts/evaluation/fireagent_bench/run_resource_experiment.py \
  --config configs/experiments/resource_benchmark_v1.yaml
```

Defaults: `workers=1`, input/agent LLM `off`, no paid API calls.

### Sharding

```bash
python scripts/evaluation/fireagent_bench/run_resource_experiment.py \
  --config configs/experiments/resource_benchmark_v1.yaml \
  --shard-count 4 \
  --shard-index 0
```

Assignment: `sha256(case_id) % shard_count == shard_index` (stable, mergeable, no duplicates).

### Resume

```bash
python scripts/evaluation/fireagent_bench/run_resource_experiment.py \
  --config configs/experiments/resource_benchmark_v1.yaml \
  --resume
```

Completed cases are skipped; config / resource SHA mismatch refuses resume.

### Resource comparison

```bash
python scripts/evaluation/fireagent_bench/compare_resource_bundles.py \
  --runs \
    outputs/resource_experiments/resource_v1/RUN_ID \
    outputs/resource_experiments/resource_v2/RUN_ID \
  --output outputs/resource_experiments/comparisons/resource_v1_vs_v2
```

Requires matching dataset SHA, runtime config SHA, and method; pairs by `case_id`. Outputs include `resource_comparison.json`, `resource_comparison.md`, and `paired_case_differences.jsonl`.

## 4. Code map (control plane)

| Layer | Path |
| --- | --- |
| Resource Bundle | `src/fire_agent_demo/resources/`, `configs/resources/`, `schemas/resource_bundle_v1/` |
| Runtime Config | `src/fire_agent_demo/config/`, `configs/runtime/`, `schemas/runtime_config_v1/` |
| Resource Experiment Runner | `src/fire_agent_demo/evaluation/resource_experiments/`, `scripts/evaluation/fireagent_bench/run_resource_experiment.py` |
| Resource Comparison | `scripts/evaluation/fireagent_bench/compare_resource_bundles.py` |
| Scenario CLI injection | `scripts/run_scenario.py` → `scenario_runner` (`--resource-config` / `--runtime-config`) |
| Bench CLI injection | `scripts/evaluation/fireagent_bench/run_fireagent_bench.py` |

## 5. Boundaries

- Do not change the route-first mainline or SAFE-Router stage order.
- Keep resource ablation separate from parameter ablation.
- Formal freeze must bind `resource_bundle_sha256`, `runtime_config_sha256`, and `dataset_sha256`.
- Do not claim foundation-model fine-tuning or `top_journal_ready=true`. Top-tier readiness still needs expert labels, IAA, private test, external baselines, real-model inference, significance tests, and a clean formal freeze.

Chinese: [`../zh-CN/07-资源配置与大规模实验.md`](../zh-CN/07-资源配置与大规模实验.md).  
Note: [`07-dynamic-reg-design.md`](07-dynamic-reg-design.md) is a separate Dynamic REG design note, not this experiment-infra guide.
