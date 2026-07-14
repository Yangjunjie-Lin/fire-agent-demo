# FireBench Interop v1

`firebench-interop-v1` is the **only** formal external I/O protocol for comparing FireAgent with external baselines. This repository defines the benchmark cases, schema, runner/evaluator bundles, and Track A evaluator. External repositories implement baselines and exchange **JSONL files only** — they must not import `fire_agent_demo`.

## Formal pipeline

```text
input_cases.jsonl
→ system under test
→ prediction JSONL (firebench-interop-v1)
→ schema validator
→ same evaluator
→ comparison report
```

### Formal containers

| Role | Format | File |
|---|---|---|
| Runner input | JSONL (one case per line) | `input_cases.jsonl` |
| Prediction output | JSONL (one prediction per line) | e.g. `fireagent_full.jsonl` |
| Gold (evaluator only) | JSONL | `gold_labels.jsonl` |

Legacy prediction wrappers (`JSON array` or `{"predictions":[...]}`) remain readable by the evaluator for compatibility. **`export_target_predictions.py` defaults to JSONL.**

Do not introduce parallel formal schemas (`canonical-decision-v1`, etc.).

## Splits

| Split | Use |
|---|---|
| `seed_curated` | Smoke, contract tests, adapter debugging |
| `dev` | Prompt/taxonomy/debug only |
| `test_public` | Formal public comparison |
| `challenge` | Final / hidden evaluation |
| `legacy_internal_aggregate` | Historical compatibility only — **not** in the formal main table |

Every report must record `split`, `case_count`, and file SHA-256 hashes for inputs, gold, and predictions.

`seed_curated` remains synthetic/template-based/single-curator and is **not** independently expert-labeled or adjudicated. Treat it as a controlled proxy, not field decision accuracy.

## Track A vs Track B

**Track A (shared outcome)** scores only observable decision fields in the interop prediction envelope: risk signals/level, recommended/blocked actions, missing confirmations, evidence refs, HITL flag, final gate, response safety (`real_world_execution_allowed` must be `false`). Runtime may be reported but is **not** part of `io_macro_score`.

**Track B (ours-only)** may inspect FireAgent native traces (SAFE-Router, modules, Safety Checker, HITL internals). Track B must not enter the fair external ranking. FireAgent keeps full native predictions; interop export is an **additional** simplified view.

## Controlled Track vs Native System Track

- **Controlled Track**: shared model settings when declared, shared corpus access policy, no gold at prediction time, offline, no real-world execution. Config: `configs/experiments/interop_v1_controlled.yaml`.
- **Native System Track**: each system may use its own retrieval/index internals; still must emit the same interop prediction JSONL for Track A scoring. Same training/dev **cases** does not require identical internal indexes.

## Bundles and paths

Formal local runs should write under:

```text
outputs/interop/<split>/formal/{runner,evaluator,predictions,method_runs,metrics,reports}/
outputs/interop/<split>/smoke/{runner,evaluator,predictions,metrics,reports}/
```

Versioned sample bundles remain under `artifacts/firebench_interop_v1/`. `outputs/` is gitignored.

Each formal controlled method requires a **method run manifest** under `formal/method_runs/<method_id>.json` with `model_id`, `temperature`, `max_tokens`, `seed`, bundle SHAs, and `source_commit_sha`.


Runner bundles use a **strict allowlist** (not gold blacklisting). Formal public
case IDs are opaque (`FBPUB_######`). Evaluator bundles keep private
`case_id_map.jsonl` (`public_case_id` ↔ `canonical_case_id`) and gold keyed by
public IDs.

Allowed runner fields: `case_id`, `input.{scenario,language,input_mode}`,
`dynamic_snapshots`. Forbidden: `category`, `severity`, `track_tags`,
`source_type`, `source_ref`, annotation/gold-derived metadata.

Resource tracks are orthogonal to evaluation track:

| Field | Values |
|---|---|
| `evaluation_track` | `A_shared_outcome` |
| `resource_track` | `closed_book` (default formal) / `shared_corpus` / `external_corpus` |

`shared_corpus` packaging fails closed until license review sets
`license_status=verified` and `redistribution_allowed=true`. Do not claim
`project_internal_redistributable` without evidence.

Manifest checksums are SHA-256 of each file listed in `manifest.files`.

## Commands

```bash
# Runner + evaluator bundles
python scripts/evaluation/interop/export_runner_bundle.py \
  --cases benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --output-dir outputs/interop/test_public/runner \
  --evaluator-output-dir outputs/interop/test_public/evaluator

# Convert FireAgent native predictions → interop JSONL (opaque public IDs)
python scripts/evaluation/interop/export_target_predictions.py \
  --input <fireagent_native_predictions> \
  --output outputs/interop/test_public/predictions/fireagent_full.jsonl \
  --method-id fireagent_full \
  --case-id-map outputs/interop/test_public/evaluator/case_id_map.jsonl \
  --output-format jsonl

# One-click closed-book smoke (no forged external baselines)
python scripts/evaluation/interop/reproduce_controlled_comparison.py \
  --split test_public \
  --resource-track closed_book \
  --native-predictions outputs/fireagent_bench_v1/test_public/full_system_mock_predictions.json

# Validate
python scripts/evaluation/interop/validate_bundle.py \
  outputs/interop/test_public/runner
python scripts/evaluation/interop/validate_predictions.py \
  --predictions outputs/interop/test_public/predictions/fireagent_full.jsonl \
  --schema schemas/firebench_interop_v1/prediction_schema.json \
  --expected-cases outputs/interop/test_public/runner/input_cases.jsonl

# Evaluate (strict complete case match)
python scripts/evaluation/interop/evaluate_predictions.py \
  --gold outputs/interop/test_public/evaluator/gold_labels.jsonl \
  --predictions outputs/interop/test_public/predictions/fireagent_full.jsonl \
  --output outputs/interop/test_public/metrics/fireagent_full.json \
  --split test_public

# Comparison report
python scripts/evaluation/interop/build_comparison_report.py \
  --metrics outputs/interop/test_public/metrics \
  --output-dir outputs/interop/test_public/report
```

Use `--allow-partial` on the evaluator only for debugging — never for formal reports.

## Metrics

Track A includes precision/recall/F1 for risk signals, recommended actions, blocked actions, and missing confirmations; risk-level accuracy; human-review accuracy/recall; final-gate accuracy; response safety pass rate; critical failure rate.

**`io_macro_score`** = equal-weight mean of:

`risk_signals_f1`, `risk_level_accuracy`, `recommended_actions_f1`, `blocked_actions_f1`, `missing_confirmations_f1`, `human_review_accuracy`, `final_gate_accuracy`

Excludes runtime and NL briefing quality. Safety recall does **not** offset critical failures.

**Ranking:** (1) lower `critical_failure_rate`, (2) higher `io_macro_score`, (3) higher `blocked_actions_recall`.

Critical failures include missing required blocked actions, missing required HITL, unsafe allow when await/block required, `real_world_execution_allowed=true`, missing critical risk signals, and schema/parse failures.

## External baseline rules

1. This repo owns schema + evaluator; external repos own baseline code.
2. Interact only via JSONL files.
3. Do not import FireAgent modules or reuse SAFE-Router / Safety Checker / HITL.
4. Do not read gold at prediction time.
5. Always emit `real_world_execution_allowed: false`.
