# 消防应急智能体研究原型

Canonical Architecture Consolidation 使物理 runtime、shared infrastructure、外部 control
planes、contracts、测试与文档对齐冻结后的权威链。本阶段仍仅为 development
evidence，现实世界自动执行始终关闭。

[English](README.md) | 中文说明

面向消防应急辅助决策的 **Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent** 研究原型（非生产指挥系统）。

> 本项目仅用于研究与本地实验，不授权任何真实世界应急执行、现场设备控制或自动化应急响应。

本项目不训练或微调基础大语言模型。只有 Agent Brain 允许调用 LLM；其余阶段均采用确定性逻辑并保持 fail-closed。

DAP-Bench v1 中名为 `A-CHAM` 的方法和 PCF v13 包均保留为旧研究线，不能视为冻结
CCCS 理论的实现。隔离的 **Context-Fibred Open-Product Quotient Synthesis**
有界 reference slice 位于 `src/fire_agent_demo/research/a_cham_cccs/`；当前范围和禁止性声明见
[`docs/research/a_cham_cccs/00_repository_gap_audit.md`](docs/research/a_cham_cccs/00_repository_gap_audit.md)。

确定性的 `situation_summary` 是 Safety Checker 与 HITL 使用的权威结构化态势。LLM 可以生成受限的 `llm_situation_assessment`，但不得覆盖或重新定义场景事实、风险等级、路由结果或动态状态。Stage Contract 会在最终释放前独立复核 mandatory actions、blocks 与 confirmations。

## 架构

权威主线：确定性输入规范化 → Incident Parsing → SAFE-Router → 按需执行
Normative Rule / Knowledge-Evidence / Operational State → Evidence Registry/Fusion → 风险/置信度 → Agent Brain → ESCP
规划与验证 → Safety Checker → HITL → 确定性 Composer → Final Gate。
业务流程外的确定性 `PipelineSupervisor` 负责请求、资源、阶段契约、
timeout、provenance 和单 LLM 边界验证，但不拥有行动权威。

canonical 架构：[`docs/zh-CN/01-系统架构.md`](docs/zh-CN/01-系统架构.md)；英文对等文档：
[`docs/en/01-system-architecture.md`](docs/en/01-system-architecture.md)。Authority and Contract Foundation–Canonical Architecture Consolidation 历史仅在
[`docs/research/architecture-evolution-history.md`](docs/research/architecture-evolution-history.md)
保留非 canonical 简要说明。

## 通用 LLM 接口

Agent Brain 通过 provider-neutral `ChatModelClient` 和
`openai_compatible` adapter 调用模型。adapter 表示通信协议，
`provider_id` 表示实际服务商或端点身份。OpenAI、SiliconFlow、
OpenRouter、DeepSeek 或自建兼容端点均可通过配置接入，无需在 Agent
Brain 中增加 provider-specific 分支。Agent Brain 与 DeepEval Judge
使用完全独立的凭证。当前边界见 canonical
[系统架构](docs/zh-CN/01-系统架构.md)。
Agent Brain 拥有 transport retry；DeepEval 拥有 evaluator-level retry，
其共享 transport retry 固定为 0。

## 安全边界

| 约束 | 取值 |
| --- | --- |
| `real_world_execution_allowed` | 恒为 `false` |
| 基础模型微调 | 不在项目范围 |
| LLM 使用 | 仅 Agent Brain；`deterministic`、`llm_mock` 或 `llm_api` |
| 持久化默认 | 关闭（`allow_persist=false`） |

视觉能力属于 SAFE-Router 下的 Context Provider：

```text
Context Providers
├─ Normative Rule
├─ Knowledge-Evidence
├─ Operational State
└─ Visual Observation Provider
```

视觉模块只输出权威 JSON，文字只是确定性 projection。`no_detection` 不能排除火灾；
`unavailable`、`timeout`、`model_error`、输入损坏或 provenance 不完整都不能降低基础风险，
也不能绕过 Risk、ESCP、Safety Checker、HITL 或 Final Gate。模块不包含第二个 LLM/VLM、
自动报警、外部通知、设备控制或默认持久化，也不会静默 fallback 到 mock 或自动下载模型。

## 运行

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --agent-brain-mode deterministic \
  --full
```

## 评估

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

## 在线模型接入

在线调用必须使用新轮换的环境变量凭证。先执行 capability probe，再冻结
Agent Brain prediction，最后由 artifact-only DeepEval Judge 读取冻结结果。
provider alias 不能证明官方模型身份。设计与限制见
[`docs/zh-CN/design/在线模型接入与能力评估.md`](docs/zh-CN/design/在线模型接入与能力评估.md)。

```bash
python scripts/evaluation/live_models/run_live_model_evaluation.py --help
```

## 资源实验

通过 Resource Bundle / Runtime Config 指定 Normative Rule / Knowledge-Evidence 资源与运行参数，再批量运行与比较（实验控制面，不属于在线决策模块）。详见 [docs/zh-CN/07-资源配置与大规模实验.md](docs/zh-CN/07-资源配置与大规模实验.md)。

已固定语义（工程基础设施）：

- `configs/resources/default_v1.yaml` — 开发用未审资源包（`allow_unreviewed_assets=true`）；不可作为论文正式结果。
- `configs/resources/formal_reviewed_v1.yaml` — 仅允许已批准资源；在语料真正审完前加载可能失败。
- Warmup **复制**前 N 个唯一 case，**不会**从正式评分集中剔除这些 case。
- 重复实验用独立 `execution_id`（`formal::<case_id>::rep_<n>`）区分。
- 资源消融记录 parent + **effective** 资源 SHA（内存过滤后的指纹）。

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

## 资源可视化管理控制面

离线、CLI-first 的 Resource Admin Control Plane 将权威资源文件索引为可重建的 SQLite 投影，并导出完全自包含的本地 Dashboard/Graph 站点。它位于在线决策链之外且不调用 LLM。详见[资源配置与大规模实验](docs/zh-CN/07-资源配置与大规模实验.md)。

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

要求干净已提交 HEAD，且不落后于 `main`。`paper_v1.yaml` 当前 `resource_experiment_required: false`（正式资源论文声明未冻结）；已提交 `test_status` 须在干净 HEAD 上重验。

## 文档

| 文档 | 链接 |
| --- | --- |
| 中文索引 | [docs/zh-CN/README.md](docs/zh-CN/README.md) |
| 英文索引 | [docs/en/README.md](docs/en/README.md) |
| 系统架构 | [docs/zh-CN/01-系统架构.md](docs/zh-CN/01-系统架构.md) |
| 运行与测试 | [docs/zh-CN/04-运行与测试.md](docs/zh-CN/04-运行与测试.md) |
| 评估与复现 | [docs/zh-CN/05-评估与复现.md](docs/zh-CN/05-评估与复现.md) |
| 资源配置与大规模实验 | [docs/zh-CN/07-资源配置与大规模实验.md](docs/zh-CN/07-资源配置与大规模实验.md) |
| 模块与代码映射 | [docs/zh-CN/03-模块与代码映射.md](docs/zh-CN/03-模块与代码映射.md) |
| Safety 与 release 架构 | [docs/zh-CN/01-系统架构.md](docs/zh-CN/01-系统架构.md) |
| 脚本说明 | [scripts/README.md](scripts/README.md) |

## 就绪摘要

| 项 | 状态 |
| --- | --- |
| 统一场景入口 | `scripts/run_scenario.py` |
| 单 LLM 边界监督管线 | 已实现 |
| FireAgent-Bench + interop | 见 `docs/en/evaluation/fireagent_bench/` |
| 正式 artifact freeze | `fireagent_bench/reproduce_paper_artifacts.py` |
| 真实世界执行 | 禁用 |
| 基础模型训练 | 不在范围 |

三套评估平面保持语义隔离：Internal 独占完整系统的确定性指标和
`FrozenPredictionBundle` 生产；External 只消费已校验的 bundle 并计算 Judge-only
指标。Canonical External Evaluation is Bundle-only，aggregate 只读取 run index；
development/formal provenance hash 必须绑定真实资产，model-family 比较必须来自显式
registry。Internal live export 必须消费覆盖 effective runtime、provider、prompt、
capability、cases、predictions 与实际资源的完整 run provenance manifest；External
live Judge 拒绝 fixture 或 provenance 不完整的 bundle。Internal 与 External 的主要
能力图实际绘制各指标独立的 95% CI，但小规模 mock/development CI 不构成模型能力结论。
