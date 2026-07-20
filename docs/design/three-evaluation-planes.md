# Three Evaluation Planes

FireAgent separates testing and evaluation into three independent planes. They do
not share runners, metric implementations, workflow jobs, or mutable artifacts.
The only intentional cross-plane bridge is the versioned
`FrozenPredictionBundle` (`frozen-prediction-bundle-v1`), produced by Internal
System Evaluation and consumed by External DeepEval after SHA validation.

Ownership prefixes and forbidden cross-imports are declared in
`configs/testing/evaluation_plane_ownership_v1.yaml` and enforced by
`scripts/maintenance/check_evaluation_architecture.py`.

| Plane | Role | Entrypoint | Config | Output root | Credentials |
| --- | --- | --- | --- | --- | --- |
| Stage-Level Component Assurance | Offline stage/unit/architecture gates | `scripts/testing/run_component_assurance.py` | `configs/testing/component_assurance_v1.yaml` | `outputs/testing/component_assurance/` | None (`LLM_*`, `DEEPEVAL_JUDGE_*`, and related keys scrubbed) |
| Internal End-to-End System Evaluation | Full-pipeline deterministic and optional live Agent Brain evaluation | `scripts/evaluation/internal/run_internal_system_evaluation.py` | `configs/evaluation/internal_system_evaluation_v1.yaml` | `outputs/evaluation/internal/` | `LLM_*` only |
| External DeepEval Black-Box Evaluation | Judge-only scoring of sealed predictions | `scripts/evaluation/external/deepeval/run_external_deepeval.py` | `configs/evaluation/external_deepeval_v1.yaml` | `outputs/evaluation/external/deepeval/` | `DEEPEVAL_JUDGE_*` only |

Shared contracts live under `src/fire_agent_demo/shared/evaluation_contracts/`,
`scripts/evaluation/contracts/`, and `schemas/evaluation/`. Shared contract code
must not execute the pipeline, call a Judge, or implement plane-specific metrics.

## Boundaries

- Component Assurance does not import Internal or External evaluation packages
  and does not use DeepEval.
- Internal System Evaluation does not import External DeepEval packages or the
  `deepeval` library, and must not read `DEEPEVAL_JUDGE_*`.
- External DeepEval does not import `scenario_runner`, runtime stages, or the
  pipeline; it must not read `LLM_*` or regenerate Agent Brain predictions.
- `real_world_execution_allowed=false` and `allow_persist=false` remain invariants
  across all planes.

Live Agent Brain probing and prediction export are Internal-plane concerns.
Live Judge probing and DeepEval scoring are External-plane concerns. Protocol
details for live transport and capability freezing are in
[`live-model-integration.md`](live-model-integration.md). Claim boundaries and
canonical offline assurance commands remain in
[`../en/05-evaluation-and-reproducibility.md`](../en/05-evaluation-and-reproducibility.md).

These planes produce development and research evidence only. They are not
firefighter-expert Gold, paper-ready empirical validation by themselves,
production validation, or formal verification.

## Final isolation rules

- Internal owns full-pipeline execution, deterministic action/Safety/HITL/release
  metrics, and FrozenPredictionBundle production. It never reads Judge artifacts.
- External consumes a validated FrozenPredictionBundle and computes Judge-only
  metrics. It never recomputes FireAgent action, Safety, HITL, or release decisions.
- External aggregation resolves every run exclusively through
  `manifests/deepeval_run_index.json`; directory discovery is not a fallback.
- The canonical External `evaluate` command requires `--bundle`. Raw cases and
  predictions are development fixtures only and can use only the mock Judge.
- Development and formal bundles bind hashes to real provenance assets. A
  non-zero digest is not sufficient when it is not derived from a real asset.
- Internal live runs bind prediction, case, capability, effective runtime,
  provider, prompt, and loaded resource provenance in one verified run manifest.
  Development bundles reject placeholders. External live Judge workflows accept
  only provenance-complete development/formal bundles.
- Internal deterministic capability plots and External Judge plots render and
  record metric-specific 95% confidence intervals without converting N/A or
  unsupported variants to zero. Tiny development/mock samples remain
  insufficient for model-capability conclusions.
- Model-family relationships come from
  `configs/providers/model_family_registry_v1.yaml`; unknown or ambiguous
  identities produce `null` comparisons rather than inferred prefixes.
