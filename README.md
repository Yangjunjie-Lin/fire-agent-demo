# Fire Emergency Agent Research Prototype

Composer + Final Gate M3 adds deterministic proof-carrying content units,
selective visibility, render-integrity checks, and release audit certificates.
It remains development evidence only: no LLM is used in Composer/Final Gate and
real-world automatic execution is disabled.

[中文说明](README.zh-CN.md) | English

**Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent** — a research prototype for fire emergency decision support (not a production command system).

> Research use only. This repository does not authorize real-world operational use, field-device control, or autonomous emergency response.

This project does not train or fine-tune foundation language models. The Agent Brain is the only component allowed to call an LLM; all other stages are deterministic and fail closed.

The LLM Agent Brain performs constrained action selection, prioritization and evidence binding within a deterministic action and safety envelope. It cannot create unauthorized actions, remove mandatory blocks, bypass HITL, modify risk thresholds or control final release.

The deterministic `situation_summary` remains the authoritative structured incident state used by Safety Checker and HITL. The LLM may produce a bounded `llm_situation_assessment`, but it cannot overwrite or redefine structured facts, risk, routing, or dynamic state. Stage contracts independently revalidate mandatory actions, blocks, and confirmations before release.

## Architecture

Mainline authority: deterministic input canonicalization → incident parsing →
SAFE-Router → selected 4A/4B/4C modules → evidence registry/fusion →
risk/confidence → Agent Brain → ESCP planning and verification → Safety
Checker → HITL → deterministic composer → final gate. An external deterministic
`PipelineSupervisor` validates requests, resources, stage contracts, timeouts,
provenance, and the single-LLM boundary; it is not an action authority.

Canonical architecture (source of truth): [`docs/zh-CN/01-系统架构.md`](docs/zh-CN/01-系统架构.md). English index: [`docs/en/README.md`](docs/en/README.md).
The frozen M1 registry and authority contracts are documented in
[`docs/en/architecture_convergence_m1.md`](docs/en/architecture_convergence_m1.md).
Safety Checker M2's deterministic action-level obligations, policy precedence,
bounded ESCP repair protocol, assurance certificates, adversarial suite, and
research limitations are documented in
[`docs/en/safety_checker_m2.md`](docs/en/safety_checker_m2.md).

## Generic LLM interface

Agent Brain uses a provider-neutral `ChatModelClient` and the
`openai_compatible` adapter. The adapter identifies the wire protocol;
`provider_id` identifies the actual service or endpoint. OpenAI, SiliconFlow,
OpenRouter, DeepSeek, or a self-hosted compatible endpoint can therefore be
selected by configuration without provider-specific Agent Brain branches.
Agent Brain and DeepEval Judge use completely separate credentials. See
[Generic LLM Interface v1](docs/en/generic_llm_interface_v1.md).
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

## Resource experiments

Pin 4A/4B resources and runtime parameters, then batch-run and compare (evaluation control plane — not online decision modules). Details: [docs/en/07-resource-configuration-and-large-scale-experiments.md](docs/en/07-resource-configuration-and-large-scale-experiments.md).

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

The offline, CLI-first Resource Admin Control Plane indexes authoritative resource files into a rebuildable SQLite projection and exports a self-contained local dashboard/graph site. It is outside the online decision path and never calls an LLM. See [the Resource Admin guide](docs/en/08-resource-admin-control-plane.md).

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
| Generic LLM interface | [docs/en/generic_llm_interface_v1.md](docs/en/generic_llm_interface_v1.md) |
| Safety Checker M2 | [docs/en/safety_checker_m2.md](docs/en/safety_checker_m2.md) |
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
