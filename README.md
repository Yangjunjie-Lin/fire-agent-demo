# Fire Emergency Agent Research Prototype

## Editable research installation

Python 3.12 is the frozen CI version. From the repository root:

```bash
python -m pip install -e ".[dev]"
```

No manual `PYTHONPATH` is required after installation. Offline A-CHAM evidence
can be verified without modifying its immutable run:

```bash
set FIREAGENT_OFFLINE_METHOD_REPRODUCTION=1
python scripts/a_cham/run_method_reproduction_v1.py --verify-existing
python -m fire_agent_demo.benchmarks.dap_bench --help
pytest -q
```

The DAP-Bench v1 method named `A-CHAM` and the PCF v13 package are preserved
legacy research lines, not implementations of the frozen CCCS theory. The
isolated bounded reference slice for **Context-Fibred Open-Product Quotient
Synthesis** lives under `src/fire_agent_demo/research/a_cham_cccs/`; its current
scope and prohibited claims are recorded in
[`docs/research/a_cham_cccs/00_repository_gap_audit.md`](docs/research/a_cham_cccs/00_repository_gap_audit.md).

For a clean semantic reproduction, pass `--output-root` to a temporary empty
directory together with `--compare-to-canonical`. The command never overwrites
the tracked canonical artifact. Phase A prohibits paid APIs, DeepEval Judge,
remote embeddings, and real-world execution.

Canonical Architecture Consolidation aligns the physical runtime, shared infrastructure,
external control planes, contracts, tests, and documentation with the frozen
authority chain. It remains development evidence only; real-world automatic
execution is disabled.

Visual context is one Context Provider under SAFE-Router:

```text
Context Providers
├─ Normative Rule
├─ Knowledge-Evidence
├─ Operational State
└─ Visual Observation Provider
```

The visual provider emits authoritative JSON only. Text is a deterministic projection;
`no_detection` cannot exclude fire, and `unavailable`, `timeout`, `model_error`, or
invalid input never lowers the non-visual risk baseline. Risk uses non-negative visual
increments, stable multi-image provenance, and fail-closed confidence/gate handling.
The provider has no LLM/VLM, alerts, notifications, device control, persistence by
default, or automatic model download.

[中文说明](README.zh-CN.md) | English

**Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent** — a research prototype for fire emergency decision support (not a production command system).

> Research use only. This repository does not authorize real-world operational use, field-device control, or autonomous emergency response.

This project does not train or fine-tune foundation language models. The Agent Brain is the only component allowed to call an LLM; all other stages are deterministic and fail closed.

The LLM Agent Brain performs constrained action selection, prioritization and evidence binding within a deterministic action and safety envelope. It cannot create unauthorized actions, remove mandatory blocks, bypass HITL, modify risk thresholds or control final release.

The deterministic `situation_summary` remains the authoritative structured incident state used by Safety Checker and HITL. The LLM may produce a bounded `llm_situation_assessment`, but it cannot overwrite or redefine structured facts, risk, routing, or dynamic state. Stage contracts independently revalidate mandatory actions, blocks, and confirmations before release.

## Architecture

Mainline authority: deterministic input canonicalization → incident parsing →
SAFE-Router → selected context providers modules → evidence registry/fusion →
risk/confidence → Agent Brain → ESCP planning and verification → Safety
Checker → HITL → deterministic composer → final gate. An external deterministic
`PipelineSupervisor` validates requests, resources, stage contracts, timeouts,
provenance, and the single-LLM boundary; it is not an action authority.

Canonical architecture: [`docs/en/01-system-architecture.md`](docs/en/01-system-architecture.md).
Chinese equivalent: [`docs/zh-CN/01-系统架构.md`](docs/zh-CN/01-系统架构.md).
Historical Authority and Contract Foundation–Canonical Architecture Consolidation context is a brief, non-canonical summary in
[`docs/research/architecture-evolution-history.md`](docs/research/architecture-evolution-history.md).

## Generic LLM interface

Agent Brain uses a provider-neutral `ChatModelClient` and the
`openai_compatible` adapter. The adapter identifies the wire protocol;
`provider_id` identifies the actual service or endpoint. OpenAI, SiliconFlow,
OpenRouter, DeepSeek, or a self-hosted compatible endpoint can therefore be
selected by configuration without provider-specific Agent Brain branches.
Agent Brain and DeepEval Judge use completely separate credentials. The current
boundary is documented in the canonical
[System Architecture](docs/en/01-system-architecture.md).
Agent Brain owns transport retries; DeepEval owns evaluator-level retries and
sets its shared transport retry count to zero.

## Safety Boundary

| Constraint | Value |
| --- | --- |
| `real_world_execution_allowed` | `false` (always) |
| Foundation-model fine-tuning | Not in scope |
| LLM usage | Agent Brain only; `deterministic`, `llm_mock`, or `llm_api` |
| Persistence default | Off (`allow_persist=false`) |

## Run

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --agent-brain-mode deterministic \
  --output-language zh-CN \
  --full
```

## Evaluate

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json
```

```bash
python scripts/evaluation/fireagent_bench/compare_methods.py \
  --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl \
  --agent-brain-mode llm_mock
```

## Live model integration

Use only newly rotated credentials through environment variables. The live
workflow is opt-in and starts with a capability probe; no provider alias is
reported as official model identity. Agent predictions are frozen before the
artifact-only DeepEval Judge reads them. See
[`docs/design/live-model-integration.md`](docs/design/live-model-integration.md)
and the secure CLI help:

```bash
python scripts/evaluation/live_models/run_live_model_evaluation.py --help
```

## Resource experiments

Pin Normative Rule / Knowledge-Evidence resources and runtime parameters, then batch-run and compare (evaluation control plane — not online decision modules). Details: [docs/en/07-resource-configuration-and-large-scale-experiments.md](docs/en/07-resource-configuration-and-large-scale-experiments.md).

Fixed semantics (engineering infra):

- `configs/resources/default_v1.yaml` — development bundle (`allow_unreviewed_assets=true`); not paper-eligible.
- `configs/resources/formal_reviewed_v1.yaml` — approved-only; load may fail until corpora are actually reviewed.
- Warmup **copies** the first N unique cases; it does **not** shrink the formal scoring set.
- Repetitions use distinct `execution_id` values (`formal::<case_id>::rep_<n>`).
- Resource ablation records parent + **effective** resource SHA (in-memory filter fingerprint).

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --resource-config configs/resources/default_v1.yaml \
  --runtime-config configs/runtime/default_v1.yaml \
  --full

python scripts/evaluation/fireagent_bench/run_resource_experiment.py \
  --config configs/experiments/resource_benchmark_v1.yaml

python scripts/evaluation/fireagent_bench/compare_resource_bundles.py \
  --runs \
    outputs/resource_experiments/resource_v1/RUN_ID \
    outputs/resource_experiments/resource_v2/RUN_ID \
  --output outputs/resource_experiments/comparisons/resource_v1_vs_v2
```

## Resource administration control plane

The offline, CLI-first Resource Admin Control Plane indexes authoritative resource files into a rebuildable SQLite projection and exports a self-contained local dashboard/graph site. It is outside the online decision path and never calls an LLM. See [resource configuration and experiments](docs/en/07-resource-configuration-and-large-scale-experiments.md).

```bash
python scripts/resource_admin/build_resource_index.py --rebuild
python scripts/resource_admin/show_resource_dashboard.py
python scripts/resource_admin/export_resource_admin_site.py --output outputs/resource_admin/site
```

## Artifact Freeze

```bash
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --preflight-only \
  --require-clean-start

python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --require-clean-start \
  --verify-deterministic
```

Requires a clean committed HEAD that is not behind `main`. `paper_v1.yaml` has `resource_experiment_required: false` until formal resource paper evidence is frozen; re-validate any committed `test_status` on clean HEAD.

## Docs

| Doc | Link |
| --- | --- |
| Chinese index | [docs/zh-CN/README.md](docs/zh-CN/README.md) |
| English index | [docs/en/README.md](docs/en/README.md) |
| Architecture | [docs/zh-CN/01-系统架构.md](docs/zh-CN/01-系统架构.md) |
| Run & test | [docs/zh-CN/04-运行与测试.md](docs/zh-CN/04-运行与测试.md) |
| Evaluation | [docs/zh-CN/05-评估与复现.md](docs/zh-CN/05-评估与复现.md) |
| Resource experiments | [docs/en/07-resource-configuration-and-large-scale-experiments.md](docs/en/07-resource-configuration-and-large-scale-experiments.md) |
| Module/code map | [docs/en/03-module-code-map.md](docs/en/03-module-code-map.md) |
| Safety and release architecture | [docs/en/01-system-architecture.md](docs/en/01-system-architecture.md) |
| Scripts | [scripts/README.md](scripts/README.md) |

## Readiness (short)

| Area | Status |
| --- | --- |
| Canonical scenario entry | `scripts/run_scenario.py` |
| Single-LLM supervised pipeline | Implemented |
| FireAgent-Bench + interop | Documented under `docs/en/evaluation/fireagent_bench/` |
| Formal artifact freeze | `reproduce_paper_artifacts.py` under `fireagent_bench/` |
| Real-world execution | Disabled |
| Foundation-model training | Out of scope |

Evaluation planes are semantically isolated: Internal owns deterministic
full-system metrics and FrozenPredictionBundle production; External consumes
validated bundles and computes Judge-only metrics. Canonical External evaluation
is Bundle-only, aggregation is run-index-only, provenance hashes are bound to
real assets for development/formal bundles, and model-family comparisons are
registry-derived. Internal live exports are built from a verified run provenance
manifest covering effective runtime, provider, prompt, capability, cases,
predictions, and loaded resources; External live Judge workflows reject fixture
or incomplete bundles. Primary Internal and External capability figures render
metric-specific 95% confidence intervals, while tiny mock/development intervals
remain non-conclusive.
