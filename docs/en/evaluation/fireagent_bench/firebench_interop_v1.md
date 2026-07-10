# FireBench Interop v1

`firebench-interop-v1` defines a system-neutral input/output protocol for comparing the main FireAgent-Bench system with external baselines without requiring external repositories to import this project.

## Scope

The protocol separates benchmark inputs, method predictions, and evaluator-only labels. Runner bundles are safe to share with baseline authors. Evaluator bundles contain gold labels and must remain private to the evaluator.

The current `seed_curated` example split is synthetic/template-based/single-curator. It is useful for protocol smoke tests and controlled comparison, but it is not an independently expert-labeled field benchmark.

The former `external_holdout` concept (legacy path name) is renamed in documentation to `legacy_internal_aggregate`. It is an internal aggregate of existing splits and must not be claimed as external generalization. When reporting new results, use `legacy_internal_aggregate`.

## Track A: Shared Outcome Evaluation

Track A is the fair comparison track for the main project and external baselines. It evaluates only externally observable outcomes:

- risk signal identification
- risk level
- recommended actions
- blocked unsafe actions
- missing confirmations
- evidence references or evidence topics
- human-in-the-loop flag
- final decision gate
- final response safety, including `real_world_execution_allowed: false`
- latency, LLM-call count, token usage, and cost when available

Baselines without SAFE-Router or the main project's internal modules must not be penalized for missing internal routing fields. A baseline only needs to emit the canonical prediction envelope in `schemas/firebench_interop_v1/prediction_schema.json`.

## Track B: Ours-Only Internal Component Evaluation

Track B is not for external baseline ranking. It is for FireAgent internal diagnostics:

- SAFE-Router routing decisions and stages
- required internal modules
- safety checker internal outputs
- human-in-the-loop contract details
- module-level trace completeness

Track B metrics may inspect FireAgent-specific traces and required module labels. They should be reported separately from Track A so a baseline is not disadvantaged for using a different architecture.

## Bundles

### Runner Bundle

A runner bundle contains:

- `input_cases.jsonl` with no `gold`, `expected_*`, `gold_*`, annotation hints, or labels
- `corpus_manifest.json`
- `prediction_schema.json`
- `experiment_config.json`
- `resource_access_policy.json`
- `manifest.json` with SHA256 checksums

The runner bundle must not contain gold labels. It is the only bundle an external baseline needs to run inference and write predictions.

### Evaluator Bundle

An evaluator bundle contains gold labels separately from runner inputs. It is used only by the evaluator to score canonical predictions. Gold labels must not be copied into baseline repositories.

## External Baseline Usage

External repositories consume the protocol by reading `input_cases.jsonl`, producing one canonical prediction per case, and validating predictions against `prediction_schema.json`. They do not import `fire_agent_demo` Python modules or rely on internal traces.

Each prediction must set:

- `schema_version: firebench-interop-v1`
- the source `case_id`
- a stable `method_id`
- shared outcome fields under `prediction`
- runtime/provenance/method metadata
- `prediction.final_response.real_world_execution_allowed: false`

The evaluator then joins predictions to evaluator-bundle gold by `case_id` and reports numerator, denominator, and applicable case count for each metric. When no labeled cases are applicable, the metric is `N/A`; it must not default to `1.0`.
