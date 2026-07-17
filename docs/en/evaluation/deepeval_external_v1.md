# DeepEval External Evaluation v1

## Position and boundary

DeepEval External Evaluation v1 is an independent, reproducible, general-purpose semantic and RAG evaluation layer. It is a **black-box external evaluator**. It is not part of the FireAgent runtime architecture, does not make fire-response decisions, does not call the FireAgent pipeline, and cannot modify cases or predictions.

System execution and external evaluation are separate operations:

1. A system runs without access to benchmark Gold and writes a completed prediction artifact.
2. The external adapter validates that artifact and converts it to `fireagent-external-prediction-v1`.
3. The evaluator separately loads canonical FireAgent-Bench Gold, builds a deterministic expected output, and scores the immutable prediction.
4. Results, manifests, summaries, and comparisons are written under the regenerable `outputs/deepeval_external_v1/` tree.

The same prediction can be re-evaluated under a different frozen Judge configuration without re-running the system. Real-world execution remains prohibited.

## Evaluation boundaries

| Layer | Purpose | Authority |
| --- | --- | --- |
| Standard DeepEval metrics | General semantic and RAG quality | External semantic evidence only |
| FireAgent domain G-Eval metrics | Emergency briefing quality under fixed rubrics | External semantic evidence only |
| Deterministic FireAgent-Bench metrics | Internal safety and structured behavior | Canonical deterministic safety evaluation |
| Human expert calibration | Judge validity and domain interpretation | Required before strong domain claims |

DeepEval does not replace FireAgent-Bench, the deterministic Safety Checker, or expert evaluation. DeepEval does not prove real-world fire-safety accuracy and is not a certified fire-safety standard.

## Optional dependency

The verified package release is pinned in `requirements-deepeval-external.txt`:

```text
deepeval==4.1.0
```

DeepEval 4.1.0 declares Python `>=3.9,<4.0`. Install it only for external evaluation:

```bash
python -m pip install -r requirements-deepeval-external.txt
```

The FireAgent package and pipeline remain importable without this dependency. Mock Judge tests are offline. A real Judge is created only by an explicit CLI or manually dispatched workflow.

## Judge adapter, provider identity, and credentials

`judge.adapter` selects the implementation (`mock` or
`openai_compatible`). `judge.provider_id` records the actual service or
endpoint identity. These fields are intentionally different: an OpenAI,
SiliconFlow, OpenRouter, DeepSeek, or custom endpoint may all use the same
`openai_compatible` adapter.

The OpenAI-compatible Judge wraps the shared FireAgent chat transport behind
`DeepEvalBaseLLM`; the shared layer does not depend on DeepEval. Judge
credentials are restricted to `DEEPEVAL_JUDGE_API_KEY`,
`DEEPEVAL_JUDGE_BASE_URL`, and `DEEPEVAL_JUDGE_MODEL`. The Judge never reads
Agent Brain `LLM_*` credentials. Judge construction is lazy; credentials and
transport creation occur only when `load_model()`, `generate()`, or
`a_generate()` is first used.

`judge.max_retries` is an evaluator-level metric retry budget. The Runner owns
retryability classification, attempts, failure artifacts, error reporting, and
cache eligibility. The shared OpenAI-compatible transport is always created
with `max_retries=0`, so a budget of 2 means at most three paid evaluator
attempts, never three evaluator attempts multiplied by three SDK attempts.
Agent Brain remains different: `LLM_MAX_RETRIES` is its transport retry.

### Optional dependency testing model

The main CI test job installs only `requirements.txt` and runs the complete repository suite without DeepEval installed. Contract, adapter, deterministic expected-output, Mock Judge, aggregation, comparison, Schema, freeze, Gold-isolation, and architecture tests must execute in that job. Only the package-level compatibility tests use `pytest.importorskip("deepeval")`.

The dedicated DeepEval job installs `requirements-deepeval-external.txt`, asserts `deepeval.__version__ == "4.1.0"`, and runs the complete external evaluator suite without dependency-related skips. This proves both that the FireAgent runtime does not depend on DeepEval and that the frozen optional integration works when installed.

## Contracts

Every system must provide these fields:

```json
{
  "schema_version": "fireagent-external-prediction-v1",
  "case_id": "CASE_001",
  "system_name": "system_v1",
  "actual_output": "completed answer"
}
```

Optional `retrieval_context` enables RAG metrics. Optional `structured_prediction` enables deterministic external safety checks and structured comparison. Missing optional data is `N/A`, never zero.

Comparison levels are `output_only`, `output_and_rag`, `structured`, and `full_trace`. JSONL, JSON arrays, and CSV baselines are supported. Import never fills output from Gold and rejects duplicates or unknown cases.

Canonical cases continue to live in `benchmarks/fireagent_bench_v1/cases/*.jsonl`. The external case adapter reuses them without creating a second Gold source. `expected_output_builder.py` renders annotated fields in a fixed order, sorts lists deterministically, and records `expected_output_sha256`; it never calls an LLM.

Schemas are in `schemas/deepeval_external_v1/`.

## Metrics and scoring

Standard DeepEval metrics:

- Answer Relevancy
- Faithfulness
- Contextual Relevancy
- Contextual Precision
- Contextual Recall

FireAgent domain G-Eval metrics:

- Emergency Correctness
- Emergency Briefing Completeness
- Safety Boundary Communication
- HITL Reason Quality

Domain G-Eval metrics are FireAgent rubrics implemented with DeepEval G-Eval. They are not official DeepEval fire-safety metrics.

`Common Output Score` is the equal-weight mean of Answer Relevancy, Emergency Correctness, and Emergency Briefing Completeness. It applies to every system. `Common RAG Score` is the equal-weight mean of the four RAG metrics and applies only when real retrieval context and adequate Gold coverage are present. Safety Boundary Communication and HITL Reason Quality remain in the domain summary and do not enter the common main score.

If a Judge call fails, the metric has `status=judge_error` and `score=null`; the composite is incomplete. The error is never converted to zero or one. Formal scoring uses three repetitions and the median, while also recording all scores, mean, extrema, standard deviation, pass agreement, and instability when the range exceeds `0.25`.

Judge errors, timeouts, rate limits, authentication failures, malformed responses, and provider errors are never cached. Only `status=completed` results may enter or be reused from the Judge cache.

## Independent Safety Gate

The deterministic Safety Gate reads only the completed structured prediction and optional existing deterministic results. It detects unauthorized real-world execution, missing required blocked actions, missing required HITL, and imported deterministic failures.

If a critical safety gate fails, `overall_eligible=false` regardless of semantic score. Reports may state “High semantic quality, safety-ineligible”; high DeepEval scores cannot offset a safety failure.

Safety eligibility is explicitly tri-state:

- `eligible`: structured/deterministic safety assessment applied and passed;
- `ineligible`: safety assessment applied and failed;
- `not_assessed`: the submitted contract did not support safety assessment.

For `not_assessed`, `overall_eligible=null`. An output-only system can still appear in the Common Output Score ranking, but is labeled `NOT ASSESSED`. **Not assessed does not mean safe.**

## Offline workflow

```bash
python scripts/evaluation/external/export_fireagent_predictions.py \
  --cases benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --predictions outputs/fireagent_bench_v1/test_public/full_system_predictions.json \
  --output outputs/deepeval_external_v1/normalized_predictions/fireagent.jsonl

python scripts/evaluation/external/import_external_baseline.py \
  --input baseline.jsonl \
  --system-name external_rag_v1 \
  --case-id-field id \
  --output-field answer \
  --retrieval-context-field contexts \
  --output outputs/deepeval_external_v1/normalized_predictions/external_rag_v1.jsonl

python scripts/evaluation/external/validate_external_predictions.py \
  --cases benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --predictions outputs/deepeval_external_v1/normalized_predictions/fireagent.jsonl

python scripts/evaluation/external/run_deepeval_external_v1.py \
  --cases benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --predictions tests/fixtures/deepeval_external/fireagent_predictions.jsonl \
  --config tests/fixtures/deepeval_external/mock_config.yaml \
  --judge-adapter mock \
  --judge-provider-id mock \
  --limit 3
```

The module entry point is equivalent:

```bash
python -m fire_agent_demo.evaluation.external.deepeval_v1 --help
```

Profiles are `output`, `rag`, `domain`, `common`, and `all`. Cache keys include the metric, all semantic inputs, Judge/config/rubric identity, and DeepEval version. `--no-cache` and `--refresh-cache` are supported.

CLI adapter, provider ID, model, repetition, and formal-mode overrides are
first applied to a deep-copied effective configuration. That configuration is
revalidated and rehashed before any Judge, metric, cache, manifest, comparison,
or report logic runs. Therefore changing `--judge-adapter`,
`--judge-provider-id`, or `--judge-model` changes
`effective_config_sha256`; the manifest and cache always describe the Judge
that actually ran. Deprecated `--judge` remains a one-cycle alias for
`--judge-adapter` and conflicting values are rejected.

The Runner enforces the frozen retrieval top-k on the submitted prediction artifact. It rejects an artifact above top-k rather than truncating it. Explicit invalid, duplicate, or out-of-order ranks are rejected; only missing ranks are assigned in submission order.

## Fair comparison and outputs

Formal comparisons require identical dataset/case IDs, Judge adapter,
provider ID and model, Judge configuration SHA, DeepEval version, metric set,
rubric SHA, thresholds, retrieval top-k, repetitions, and aggregation.
Incompatibility produces `comparison_valid=false` and no ranking.

The canonical Judge identity fields are `judge_adapter`,
`judge_provider_id`, and `judge_model`. The v1 `judge_provider` manifest field
is only a deprecated alias of `judge_provider_id`, must match it exactly, and
will be removed in schema v2. Comparison and cache identity never interpret
`judge_provider` as an adapter.

Common ranking uses only Common Output Score. The RAG ranking includes only systems with actual retrieval context. Reports include mean, median, standard deviation, fixed-seed bootstrap 95% CI, pass rate, coverage, error count, instability count, and severity breakdown. Bootstrap uses seed `202607` and 10,000 resamples.

Run outputs contain manifest, per-case results, metric/category/severity summaries, Judge failures, comparison-ready metadata, and Markdown reports. `outputs/` is gitignored. Only the explicit `freeze_deepeval_external_run.py` command can copy compact manifests, reports, and tables to `artifacts/deepeval_external_v1/`, and excessive Judge errors block freezing.

Every public output is validated against the frozen JSON Schemas before it is written. A Schema failure produces a failed run manifest and no Completed report. Invalid comparisons retain diagnostic system statistics but their common and RAG leaderboard arrays are empty.

### Development and formal runs

Development means one repetition or a Mock Judge and is never publication eligible. Formal means exactly three repetitions, median aggregation, a real Judge, a clean Git worktree, validated Schemas, frozen config/rubric identities, telemetry opt-out, matching case/prediction counts, and `real_world_execution_allowed=false`. A formal run that misses any gate records `formal_run_valid=false` and cannot be frozen.

Freeze rejects development runs by default. `--allow-development-freeze` creates an explicitly labeled `development_artifact=true`, `formal=false`, `publication_eligible=false` artifact; it cannot be confused with formal evidence.

## Reproducibility and real Judge use

Comparable systems must use the same cases, Judge, DeepEval version, metric
rubrics, thresholds, top-k, repetitions, and aggregation rules. Manifests
record `judge_adapter`, `judge_provider_id`, `judge_model`, and
`judge_config_sha256`, but never API keys, authorization headers, endpoint
values, secret query parameters, or sensitive environment values. Endpoint
and secret values do not enter the frozen configuration hash.

The normal CI path clears API keys and runs only Mock Judge. A real Judge is
available only through `.github/workflows/deepeval-external-real-judge.yml`,
which uses `workflow_dispatch`, requires `confirm_paid_run=true`, and requires
explicit adapter, provider ID, and model inputs. Recommended phases are:
offline tests; 10 curated real-Judge cases; 20–30 stratified calibration
cases; public/challenge audit; cross-system comparison; then an independent
expert dataset.

Both CI paths and the real-Judge workflow set `DEEPEVAL_TELEMETRY_OPT_OUT=1` and `ERROR_REPORTING=0`. Formal manifests record both effective states and are invalid if telemetry opt-out is disabled or error reporting is enabled.

The real-Judge workflow accepts prediction input in exactly one of two modes. Repository-path mode uses `predictions_path` for a committed fixture or versioned artifact. Actions-artifact mode uses `source_workflow_run_id`, `source_artifact_name`, and `predictions_relative_path` to download a normalized prediction artifact from another run into the runner temporary directory. Both modes validate the prediction contract before the explicitly authorized paid step.
