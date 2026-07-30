# Running and Testing

Vision defaults to disabled/mock and downloads no weights. Unified example: `python scripts/run_scenario.py --scenario "Possible flame in the warehouse." --image examples/vision/local/fire_sample.jpg --vision-config configs/runtime/stages/vision_provider_v1.yaml --agent-brain-mode deterministic --full --pretty`. Stage-only example: `python scripts/vision/run_image_detection.py --image examples/vision/local/fire_sample.jpg --config configs/runtime/stages/vision_provider_v1.yaml --pretty`; it emits observation JSON and makes no risk decision. Real-model tests require an explicitly prepared local manifest and `pytest -m vision_model`; default CI runs mock, schema, integration, security, and failure-semantics tests only.

The image CLI returns non-zero for missing, escaped, malformed, or rejected images;
an explicitly disabled provider returns `unavailable/unknown` JSON. Explicit real
configuration with missing or mismatched local weights fails and never falls back to
mock. `--annotate` requires an explicit output path. Output JSON contains no absolute
paths, image bytes, or Ultralytics objects. Freshness with missing `captured_at` is
`unknown` (`freshness_assessable=false`, `is_stale=null`); tests inject a fixed
`evaluated_at` and TTL. Multi-image aggregation uses max supported hazard with stable
dominant-observation provenance.

```bash
python scripts/run_scenario.py \
  --scenario "Shopping mall electrical-room fire with heavy smoke." \
  --agent-brain-mode llm_mock \
  --output-language en \
  --full

python -m compileall src scripts tests
python -m pytest tests -q
python scripts/testing/run_component_assurance.py
```

Effective mode precedence is explicit request override, then runtime
`default_mode`, then `deterministic`. `llm_api` uses the generic
`openai_compatible` adapter; provider identity is configured independently
with `LLM_PROVIDER_ID`. API, timeout, parsing, or validation failure uses the
complete deterministic fallback. See
[`01-system-architecture.md`](01-system-architecture.md).

## Three evaluation planes (command entrypoints)

Full boundaries are in
[`05-evaluation-and-reproducibility.md`](05-evaluation-and-reproducibility.md)
and [`../design/three-evaluation-planes.md`](../design/three-evaluation-planes.md).

```bash
# 1) Component Assurance (offline, no credentials)
python scripts/testing/run_component_assurance.py

# 2) Internal System Evaluation (offline subset / live Agent)
python scripts/evaluation/internal/run_internal_system_evaluation.py all-offline
python scripts/evaluation/internal/run_internal_system_evaluation.py live-probe -- --help

# 3) External DeepEval (Judge only; sealed FrozenPredictionBundle)
python scripts/evaluation/external/deepeval/run_external_deepeval.py validate-bundle -- --help
python scripts/evaluation/external/deepeval/run_external_deepeval.py probe -- --help
```

## Live model capability evaluation

Live calls are opt-in and must use newly rotated credentials supplied through
the shell environment. Never put a credential in a command, YAML file, fixture,
log, or artifact. Internal and External use separate workflows and credential
prefixes (`LLM_*` vs `DEEPEVAL_JUDGE_*`). Start with offline help/dry-run:

```bash
python scripts/evaluation/internal/run_internal_system_evaluation.py --help
python scripts/evaluation/internal/run_internal_system_evaluation.py live-probe -- \
  --provider-config configs/providers/ainsv_openai_compatible.example.yaml \
  --models gpt-5.6-sol --variants medium --dry-run

python scripts/evaluation/external/deepeval/run_external_deepeval.py --help
python scripts/evaluation/external/deepeval/run_external_deepeval.py probe -- --dry-run
```

Only after explicit paid-run confirmation should a probe use `LLM_API_KEY` or
`DEEPEVAL_JUDGE_API_KEY`. The Agent probe (SDK path) freezes a capability
profile under `outputs/evaluation/internal/`; prediction generation consumes
that profile; `export-predictions` writes a `FrozenPredictionBundle`. DeepEval
validates and reads that bundle only on the External plane, remains outside the
runtime authority chain, and writes to `outputs/evaluation/external/deepeval/`.
Use `aggregate` followed by `plot` to reproduce tables and figures from frozen
CSVs. Stages in one workflow share a `RunBudgetLedger`.

The canonical External `evaluate` command accepts `--bundle` only. Raw
`--cases`/`--predictions` inputs belong to the development fixture compatibility
CLI and cannot select a live Judge. Run `validate_external_outputs.py` after
aggregate and plot; run `validate_internal_outputs.py` after Internal aggregate.
