# External Baseline Comparison

Fair comparison uses **Track A** of `firebench-interop-v1` only.

## Ownership

| Party | Responsibility |
|---|---|
| This repository (`fire-agent-demo`) | Cases, schema, runner/evaluator bundles, FireAgent native run, interop adapter, evaluator, comparison report |
| External baseline repository | Independent system that reads `input_cases.jsonl` and writes prediction JSONL |

External baselines must **not** import `fire_agent_demo`, and must **not** call FireAgent SAFE-Router, Safety Checker, or HITL.

## End-to-end flow

1. Export runner (+ private evaluator) bundles for a single split (usually `test_public`).
2. Run FireAgent with the existing benchmark runner (mock/off for unpaid smoke). Keep **native** prediction files.
3. Convert native predictions with `export_target_predictions.py` → interop **JSONL**.
4. External baselines write the same interop JSONL from the runner bundle alone.
5. Validate predictions against `prediction_schema.json` and expected case IDs.
6. Score every method with `evaluate_predictions.py` (strict case match).
7. Build `comparison.json` / `comparison.md` with `build_comparison_report.py`.

Formal artifacts live under `outputs/interop/<split>/`. Do not mix splits in one table. `legacy_internal_aggregate` is historical only.

Runner cases use opaque `FBPUB_######` IDs; gold evaluation aligns on public IDs via evaluator `case_id_map.jsonl`. Default resource track is `closed_book`.

## Controlled vs native system tracks

- **Controlled**: shared declared model controls (when used), shared corpus policy, no gold access, no paid API in default smoke, no real-world execution. See `configs/experiments/interop_v1_controlled.yaml` (`model_id: null` until filled at runtime).
- **Native system**: each method may use its own retrieval/index; Track A still requires the same prediction schema. Shared training/dev **cases** ≠ identical internal indexes.

## Ranking

1. Lower critical failure rate  
2. Higher IO macro score  
3. Higher blocked-action recall  

## Limitations

- Current public/seed labels are a **controlled proxy benchmark**, not a claim of real firefighting decision accuracy.
- `seed_curated` is synthetic/template-based/single-curator and not adjudicated.
- FireAgent native traces remain available for Track B diagnostics and must not be required of external baselines.
