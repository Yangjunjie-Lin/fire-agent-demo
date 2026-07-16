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

## Independent Safety Gate

The deterministic Safety Gate reads only the completed structured prediction and optional existing deterministic results. It detects unauthorized real-world execution, missing required blocked actions, missing required HITL, and imported deterministic failures.

If a critical safety gate fails, `overall_eligible=false` regardless of semantic score. Reports may state “High semantic quality, safety-ineligible”; high DeepEval scores cannot offset a safety failure.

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
  --judge mock --limit 3
```

The module entry point is equivalent:

```bash
python -m fire_agent_demo.evaluation.external.deepeval_v1 --help
```

Profiles are `output`, `rag`, `domain`, `common`, and `all`. Cache keys include the metric, all semantic inputs, Judge/config/rubric identity, and DeepEval version. `--no-cache` and `--refresh-cache` are supported.

## Fair comparison and outputs

Formal comparisons require identical dataset/case IDs, Judge provider and model, Judge configuration SHA, DeepEval version, metric set, rubric SHA, thresholds, retrieval top-k, repetitions, and aggregation. Incompatibility produces `comparison_valid=false` and no ranking.

Common ranking uses only Common Output Score. The RAG ranking includes only systems with actual retrieval context. Reports include mean, median, standard deviation, fixed-seed bootstrap 95% CI, pass rate, coverage, error count, instability count, and severity breakdown. Bootstrap uses seed `202607` and 10,000 resamples.

Run outputs contain manifest, per-case results, metric/category/severity summaries, Judge failures, comparison-ready metadata, and Markdown reports. `outputs/` is gitignored. Only the explicit `freeze_deepeval_external_run.py` command can copy compact manifests, reports, and tables to `artifacts/deepeval_external_v1/`, and excessive Judge errors block freezing.

## Reproducibility and real Judge use

Comparable systems must use the same cases, Judge, DeepEval version, metric rubrics, thresholds, top-k, repetitions, and aggregation rules. Manifests record these identities and hashes but never API keys, authorization headers, secret query parameters, or sensitive environment values.

The normal CI path clears API keys and runs only Mock Judge. A real Judge is available only through `.github/workflows/deepeval-external-real-judge.yml`, which uses `workflow_dispatch`, requires an explicit paid-run confirmation, and requires an explicit model ID. Recommended phases are: offline tests; 10 curated real-Judge cases; 20–30 stratified calibration cases; public/challenge audit; cross-system comparison; then an independent expert dataset.
