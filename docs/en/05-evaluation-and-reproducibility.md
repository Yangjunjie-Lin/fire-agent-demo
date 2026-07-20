# Evaluation and Reproducibility

All development gates are offline and deterministic unless a plane explicitly
opts into a paid live workflow. Offline gates use policy fixtures, synthetic
adversarial cases, and mock model paths. Results are development evidence only,
not firefighter-expert Gold, paper-ready empirical validation, production
validation, or formal verification.

## Three Evaluation Systems

FireAgent maintains three independent evaluation/testing planes. They do not
share runners, metric implementations, CI jobs, or mutable output trees. The
only cross-system bridge is a sealed `FrozenPredictionBundle`
(`frozen-prediction-bundle-v1`): Internal System Evaluation exports it; External
DeepEval validates SHA bindings and scores it as a black box. Design ownership
is summarized in
[`../design/three-evaluation-planes.md`](../design/three-evaluation-planes.md)
and enforced by `configs/testing/evaluation_plane_ownership_v1.yaml`.

### 1. Stage-Level Component Assurance

Offline stage, shared-library, architecture, and Safety/Release contract tests.
No network, no paid API calls, no full-pipeline evaluation suite, and no
external Judge.

| Item | Path |
| --- | --- |
| Entrypoint | `python scripts/testing/run_component_assurance.py` |
| Config | `configs/testing/component_assurance_v1.yaml` |
| Output root | `outputs/testing/component_assurance/` |
| Credentials | Scrubbed (`LLM_*`, `DEEPEVAL_JUDGE_*`, and related keys emptied) |
| Workflow | `.github/workflows/component-assurance.yml` |

### 2. Internal End-to-End System Evaluation

Full-pipeline deterministic evaluation (benchmark, security, robustness,
ablations) plus optional live Agent Brain probe/prediction stages. May execute
the FireAgent pipeline under controlled offline or explicitly confirmed live
settings. Must not import DeepEval or read Judge credentials.

| Item | Path |
| --- | --- |
| Entrypoint | `python scripts/evaluation/internal/run_internal_system_evaluation.py <command>` |
| Config | `configs/evaluation/internal_system_evaluation_v1.yaml` |
| Output root | `outputs/evaluation/internal/` |
| Credentials | `LLM_*` only (`DEEPEVAL_JUDGE_*` refused) |
| Workflows | `.github/workflows/internal-system-evaluation.yml`, `.github/workflows/internal-live-model-evaluation.yml` |

Canonical subcommands include `benchmark`, `security`, `robustness`,
`ablations`, `all-offline`, `live-probe`, `live-predictions`, `aggregate`,
`plot`, and `export-predictions`. Live stages within one workflow share a
persisted `RunBudgetLedger` so later stages cannot reset the request/token
budget.

Historical offline assurance scripts under `scripts/evaluation/assurance/`
remain available as Internal-plane development gates (see below). Prefer the
canonical Internal entrypoint for new work; keep claim language identical:
fixture evidence only, not expert Gold or production readiness.

### 3. External DeepEval Black-Box Evaluation

Judge-only semantic evaluation of sealed predictions. Cannot execute the
pipeline, import runtime stages, mutate predictions, or read Agent Brain
credentials.

| Item | Path |
| --- | --- |
| Entrypoint | `python scripts/evaluation/external/deepeval/run_external_deepeval.py <command>` |
| Config | `configs/evaluation/external_deepeval_v1.yaml` (Judge detail also in `configs/evaluation/deepeval_live_judge_v1.yaml`) |
| Output root | `outputs/evaluation/external/deepeval/` |
| Credentials | `DEEPEVAL_JUDGE_*` only (`LLM_*` refused) |
| Workflows | `.github/workflows/external-deepeval-evaluation.yml`, `.github/workflows/external-deepeval-offline-contracts.yml` |

Canonical subcommands include `probe`, `validate-bundle`, `evaluate`,
`aggregate`, `plot`, `calibrate`, and `export-report`. Live Judge stages share
their own workflow `RunBudgetLedger`. DeepEval remains an optional dependency
(`deepeval==4.1.0` via `requirements-deepeval-external.txt`).

### FrozenPredictionBundle bridge

```text
Internal live/offline predictions
  -> export-predictions (FrozenPredictionBundle + SHA bindings)
  -> External validate-bundle
  -> External evaluate (Judge metrics only)
```

Shared contract code lives in
`src/fire_agent_demo/shared/evaluation_contracts/` and
`schemas/evaluation/frozen_prediction_bundle_v1.schema.json`. That package must
not run the pipeline or a Judge.

Internal live predictions also produce a single
`run_provenance_manifest.json`. It verifies the prediction and case files,
capability manifest, provider catalog, redacted environment-resolved runtime
configuration, prompt builder/source plus per-case transport-message hashes, and
the actually loaded resource files. Development exports have no placeholders
and set `reproducibility_complete=true`; `real_world_execution_allowed` and
`allow_persist` remain false. External live Judge workflows accept only complete
development/formal bundles through the neutral shared-contract validator.

Live transport, SDK-path capability probing, metric applicability, and research
boundaries are documented in
[`../design/live-model-integration.md`](../design/live-model-integration.md).

## Canonical Internal offline assurance commands

These remain the documented offline Internal-plane assurance surface:

```bash
python scripts/evaluation/assurance/run_benchmark.py --suite all
python scripts/evaluation/assurance/run_attacks.py --suite all
python scripts/evaluation/assurance/run_metamorphic.py --suite all
python scripts/evaluation/assurance/run_ablations.py --suite all
python scripts/evaluation/assurance/compare_baseline.py --suite all
python scripts/evaluation/assurance/generate_report.py --suite all

python scripts/evaluation/fireagent_bench/run_fireagent_bench.py --help
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --help
```

Equivalent orchestration through the Internal entrypoint:

```bash
python scripts/evaluation/internal/run_internal_system_evaluation.py all-offline
```

Use `--suite safety` or `--suite release` for the corresponding assurance
surface. Historical v1 comparison is reported as `v1_offline_approximation` or
`controlled_v1_approximation`; it is not represented as an exact replay of a
historical online system.

Canonical Architecture Consolidation behavior equivalence compares the frozen
`develop` baseline and current architecture using fixed inputs, configuration,
resource bundle, seed, language, and offline model mode. Only timing, temporary
paths, source SHA, workflow IDs, audit timestamps, and machine-specific absolute
paths may be normalized. Runtime output, safety, release, and metric semantics
must match.

```bash
python scripts/maintenance/compare_m4_behavior.py --baseline-sha <BASE_SHA>
python scripts/maintenance/check_architecture_convergence.py
python scripts/maintenance/check_evaluation_architecture.py
python scripts/maintenance/check_documentation_links.py
```

Development gates leave `OPENAI_API_KEY`, Judge credentials, and provider
credentials empty. They enforce `real_world_execution_allowed=false`,
`allow_persist=false`, and `paid_api_calls=0`.

Detailed FireAgent-Bench protocols remain under
[evaluation/fireagent_bench](evaluation/fireagent_bench/README.md). Claims must
distinguish deterministic fixture evidence, synthetic attacks, internal/curated
splits, and genuine external holdouts. External DeepEval protocol detail remains
under [evaluation/deepeval_external_v1.md](evaluation/deepeval_external_v1.md);
live black-box scoring uses the External plane entrypoint and
`outputs/evaluation/external/deepeval/`, not a unified live runner.

The live integration protocol is documented in
[`../design/live-model-integration.md`](../design/live-model-integration.md).
Internal live workflows report deterministic metrics with explicit N/A
denominators; External workflows report artifact-only DeepEval Judge scores.
Primary Internal capability curves and External Judge score/pass-rate plots
render metric-specific 95% bootstrap confidence intervals and record their
columns, point counts, sample size, applicability, N/A count, and
`insufficient_power` status. Judge errors and N/A observations do not enter the
pass-rate denominator. Tiny mock/development intervals do not establish model
superiority or live capability.
Neither plane treats Judge scores as ground-truth accuracy. No provider alias is
reported as an official model identity, and no production or real-world readiness
claim is made.

Internal aggregation owns deterministic system metrics and ignores the External
output tree. External aggregation owns Judge-only metrics and discovers results
only through `deepeval_run_index.json`; it cannot recompute action, Safety, HITL,
or release correctness. The canonical External CLI is FrozenPredictionBundle-only.
Development/formal bundles require file-bound provenance fingerprints, and model
families are resolved from the explicit project registry rather than string
prefix heuristics.
