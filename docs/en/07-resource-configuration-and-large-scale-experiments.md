# Resource Configuration and Large-Scale Experiments

Formal experiment infrastructure. The online architecture source of truth remains [`../zh-CN/01-系统架构.md`](../zh-CN/01-系统架构.md). This document covers only the **evaluation control plane after Evaluation Record** — not new online decision modules.

This project does not train or fine-tune foundation language models. LLM APIs are constrained inference only. Optimization focuses on resource enrichment, weight/threshold calibration, resource ablation, and benchmark-driven evaluation. `real_world_execution_allowed=false`.

## 1. Placement

```text
Online mainline (unchanged)
  Scenario → SAFE-Router → Normative Rule / Knowledge-Evidence / Operational State → Risk → Agent → Safety/HITL → Final Gate
  → Evaluation Record

Experiment control plane (this doc)
  Resource Bundle + Runtime Config
  → Large-scale Runner (warmup / repetitions / sharding / resume)
  → Experiment Registry + Performance Metrics
  → Resource Comparison / Ablation / Report
```

| Component | Role |
| --- | --- |
| Resource Bundle | `configs/resources/*.yaml`; pins Normative Rule Context rules, Knowledge-Evidence Context evidence/KG, Operational State Context policy; fingerprint `resource_bundle_sha256` |
| Runtime Config | `configs/runtime/*.yaml`; top-k, risk weights, thresholds; fingerprint `runtime_config_sha256` |
| Large-scale Runner | `run_resource_experiment.py`; batch execute, score, write artifacts |
| Experiment Registry | Experiment manifest / environment / dataset·resource·runtime SHAs |
| Performance Metrics | Real `latency_ms`, full-module latency, throughput; cold vs warm cache; warmup isolated in `warmup_metrics.json` |
| Resource Comparison | `compare_resource_bundles.py`; paired comparison under same dataset / runtime / method |

Interactive entry: `scripts/run_scenario.py`. Formal large-scale entry: `run_resource_experiment.py`. Both share the same Resource Bundle and Runtime Config loaders.

## 2. Defaults and review policy

| Kind | Default path | Notes |
| --- | --- | --- |
| Resource Bundle (dev) | `configs/resources/default_v1.yaml` | `allow_unreviewed_assets=true`; usable with current candidate corpora; **not** paper-eligible |
| Resource Bundle (formal) | `configs/resources/formal_reviewed_v1.yaml` | Approved-only; load **may fail** until corpora are actually reviewed (expected) |
| Runtime Config | `configs/runtime/default_v1.yaml` | Versioned runtime parameters |
| Large-scale experiment (dev) | `configs/experiments/resource_benchmark_v1.yaml` | `formal_mode=false`; binds `default_v1` |
| Large-scale experiment (formal example) | `configs/experiments/resource_benchmark_formal_v1.example.yaml` | `formal_mode=true`; binds `formal_reviewed_v1` |

`run_scenario.py` and `run_fireagent_bench.py` both accept `--resource-config` and `--runtime-config`.

`formal_reviewed_resource_ready` remains **false**: approved-only loading/validation exists in engineering, but reviewed corpora are not ready yet.

## 3. Canonical commands

### Single scenario

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --resource-config configs/resources/default_v1.yaml \
  --runtime-config configs/runtime/default_v1.yaml \
  --full
```

### Scenario + Operational State Context

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --resource-config configs/resources/default_v1.yaml \
  --runtime-config configs/runtime/default_v1.yaml \
  --dynamic-state-json data/examples/dynamic_state.json
```

Dynamic-state snapshots are schema/policy-validated (`dynamic_state_validation`); invalid snapshots are rejected.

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

Skips completed work by `execution_id`; refuses resume on config / resource / runtime / dataset SHA mismatch, or repetitions / warmup mismatch.

### Resource comparison

```bash
python scripts/evaluation/fireagent_bench/compare_resource_bundles.py \
  --runs \
    outputs/resource_experiments/resource_v1/RUN_ID \
    outputs/resource_experiments/resource_v2/RUN_ID \
  --output outputs/resource_experiments/comparisons/resource_v1_vs_v2
```

Requires matching dataset SHA, runtime config SHA, and method; pairs by `case_id`. Outputs include `resource_comparison.json`, `resource_comparison.md`, and `paired_case_differences.jsonl`.

## 4. Fixed semantics (Formal Experiment Correctness)

### 4.1 Warmup

- Warmup **copies** the first N unique cases after sharding and **before** repetition expand (`phase=warmup`).
- Warmup does **not** remove those cases from the formal scoring set; formal still runs the **full** unique set × `repetitions`.
- Warmup predictions are excluded from `predictions.jsonl` / evaluations / case_metrics; written separately to `warmup_metrics.json`.
- Warmup `execution_id`: `warmup::<case_id>::<index>`.

### 4.2 Repetition identity (`execution_id`)

- Formal repetitions: `execution_id=formal::<case_id>::rep_<n>` with `repetition_index=n`.
- Checkpoint / resume / failure tracking keys on `execution_id` so multi-rep rows for the same `case_id` do not overwrite each other.
- Evaluation artifacts may split by repetition (e.g. `evaluations_by_repetition/`).

### 4.3 Resource ablation fingerprint (effective SHA)

- Non-ablation: `effective_resource_bundle_sha256` equals the parent bundle SHA.
- Ablation: compute an **effective** fingerprint after in-memory filtering (parent SHA, parent bundle config SHA, disabled list, rule/evidence/triple ids, suppress-dynamic flag); `effective_resource_bundle_id = parent_id::ablation_key`.
- Effective manifests include `bundle_config_sha256` and parent/effective identity. Resource `formal_resource_eligible` is distinct from experiment formal eligibility.

### 4.4 Full-module latency

- Pipeline records real `module_latency_ms` (including Normative Rule / Knowledge-Evidence / Operational State and surrounding modules); skipped modules are `0.0` with an explicit skip mark.
- Performance artifacts separate warmup vs formal; do not invent fixed latencies.

### 4.5 Freeze and resource validation

- Freeze can run resource / runtime / performance-integrity validators (`freeze_resource_validation_ready=true`).
- **Engineering freeze** (without `--require-clean-start`) writes only under `outputs/freeze_engineering/<run_id>/` and must **not** modify `artifacts/fireagent_bench_v1/paper/`.
- **Formal freeze** requires `--require-clean-start` + staging + **batch transactional publish** (all required mappings succeed or the whole batch rolls back); dirty / behind-main / validator failures exit nonzero.
- `configs/experiments/paper_v1.yaml` currently sets `resource_experiment_required: false` — **formal resource paper claims are not frozen yet**.
- Committed `test_status` may refer to an earlier formal run; re-validate on a clean HEAD and do not treat it as current evidence. Engineering evidence: `outputs/manual/final_formal_readiness_test_status.json`.

### 4.6 Formal gate, throughput, resume, readiness

- `formal_mode=false`: dirty / behind / candidate allowed; `execution_class=development`, `formal_eligible=false`.
- `formal_mode=true`: gate before warmup/formal cases (clean, behind=0, approved-only, no mock, no default-mock Operational State Context); failures write `formal_gate.json` and exit 2.
- Formal throughput uses `formal_wall_clock_seconds`; warmup is excluded from the formal denominator; also report `total_run_cases_per_second`.
- Resume: completed formal `execution_id`s must have predictions; missing → integrity failure (exit 4). Resource mutation blocks resume.
- Ablation writes `parent_resource_manifest.json` + `effective_resource_manifest.json`; `resource_manifest.json` is the effective view.
- Preflight: `check_large_scale_readiness.py`. Unified smoke: `run_large_scale_readiness_smoke.py`.

## 4.5 Formal experiment contract (closure)

| Topic | Behavior |
| --- | --- |
| `required_layers` | Typed YAML + schema; explicit layer contract. Ablation names do **not** auto-relax requirements. Resolved values are written to `experiment_config.resolved.yaml`. |
| Pre-execution contract | Runs before warmup/cases: resource eligibility, layer counts, dynamic coverage, git clean, behind-main, manifest schema. Formal failure → `pre_execution_contract.json`, zero provider API calls. |
| Post-execution integrity | After cases: formal failures, resource mutation, resume/performance integrity, manifest identity. |
| Dynamic coverage | `dynamic_snapshot_suppressed=false` does **not** imply availability; required dynamic layer needs valid per-case snapshots or an audited bundle default. |
| Corpus SHA | Parent file SHA vs effective in-memory record corpus SHA are separate; ablations fingerprint filtered records via `fingerprint_records()`. |
| Performance integrity | Real `validate_performance_integrity()` result in runner; not derived from resource mutation. Written to `performance_integrity_validation.json`. |
| Formal eligibility | Single formula via `compute_final_formal_eligible()`; `formal_eligible` and `experiment_formal_eligible` must match. |
| Bundle default dynamic | Verified snapshot + SHA + review via `resolve_bundle_default_dynamic_state()`; `case_id` passed to validator; backend name alone is insufficient. |
| Dynamic coverage audit | Invalid per-case snapshots become `invalid_dynamic_state_case_ids`; audit continues for remaining cases. |
| Freeze completion | Disk validator compares publish/freeze mirrored fields strictly (including rollback, backup cleanup, lock metadata); only committed publish requires Paper current transaction ID and full committed-transaction semantics; final disk validation rejects `not_started`/`pending`; uncommitted/rolled-back contracts are explicit; successful rollback cleans transaction residue; invalid existing Paper fails closed; per-mapping validation and per-item rollback are audited independently. |
| Numeric integrity | Performance validator treats `latency_ms=0.0` as valid; only `None` triggers fallback fields. |
| Parent corpus SHA | Parent `evidence_corpus_sha256` and `triple_corpus_sha256` are independent; combined `knowledge_layer.corpus_sha256` hashes both. |

Example ablation config: `configs/experiments/resource_ablation_formal_v1.example.yaml`.

## 5. Code map (control plane)

| Layer | Path |
| --- | --- |
| Resource Bundle | `src/fire_agent_demo/resources/`, `configs/resources/`, `schemas/resource_bundle_v1/` |
| Dynamic-state validation | `src/fire_agent_demo/resources/dynamic_state_validation.py`, `schemas/dynamic_state_v1/` |
| Runtime Config | `src/fire_agent_demo/config/`, `configs/runtime/`, `schemas/runtime_config_v1/` |
| Resource Experiment Runner | `src/fire_agent_demo/control_planes/evaluation/resource_experiments/`, `scripts/evaluation/fireagent_bench/run_resource_experiment.py` |
| Resource Comparison | `scripts/evaluation/fireagent_bench/compare_resource_bundles.py` |
| Module timing | `src/fire_agent_demo/runtime/pipeline/timing.py` |
| Freeze validators | `src/fire_agent_demo/control_planes/evaluation/freeze/` |
| Scenario CLI injection | `scripts/run_scenario.py` → `scenario_runner` (`--resource-config` / `--runtime-config`) |
| Bench CLI injection | `scripts/evaluation/fireagent_bench/run_fireagent_bench.py` |

## 6. Boundaries

- Do not change the route-first mainline or SAFE-Router stage order.
- Keep resource ablation separate from parameter ablation.
- Formal freeze must bind `resource_bundle_sha256` (and effective SHA under ablation), `runtime_config_sha256`, and `dataset_sha256`.
- Do not claim foundation-model fine-tuning or `top_journal_ready=true`. Top-tier readiness still needs expert labels, IAA, private test, external baselines, real-model inference, significance tests, and a clean formal freeze.
- Keep honest: `formal_reviewed_resource_ready`, `parameter_calibration_ready`, `expert_evaluation_ready`, `real_model_ready`, `paper_ready`, and `artifact_freeze_executed_on_clean_head` remain false (`external_baseline_ready` is partial).

Chinese: [`../zh-CN/07-资源配置与大规模实验.md`](../zh-CN/07-资源配置与大规模实验.md).  
Dynamic REG runtime design belongs to the Context and Risk sections of the canonical architecture; this document covers the separate offline experiment infrastructure.
