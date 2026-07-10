# 消防应急智能体研究原型

[English](README.md) | 中文说明

本项目是一个面向消防应急辅助决策的 **Rule-Evidence-State Fusion with AI Semantic Adapter, SAFE-Router and Safety-Constrained Agent** research prototype。

> 本项目仅用于研究与本地实验，不授权任何真实世界应急执行、现场设备控制或自动化应急响应。

## 一句话方法论

```text
AI Semantic Adapter / SAFE-Router Stage-1 input normalization
+ optional LLM input interpreter + 4B-backed signal profile
+ deterministic SAFE-Router + 规则-证据-状态融合 + 安全约束 LLM briefing
```

核心思想是：消防应急辅助决策不能只依赖 LLM 的自由判断，也不能只依赖静态规则。系统需要把受控自然语言语义整理、deterministic supervisor routing、受控静态知识刷新、规则、证据、动态状态、风险评估、Safety Checker、HITL 和 final gated briefing 组织成一条可审计、可测试、可评估的链路。

## 当前主线（route-first；已实现）

```text
Scenario Input
→ AI Semantic Adapter / SAFE-Router Stage-1
  → optional LLM input interpreter off / mock / api
  → input consistency checker
  → 4A/4B 语料信号 profile（仅作 routing signal，不等于正式检索）
→ Incident Parsing Only
→ SAFE-Router Stage 2-5 可执行 plan（selected_tools 真正门控模块调用）
→ 仅执行 selected modules
  → 4A Rule Evidence Layer（若选中）
  → 4B Knowledge Evidence Layer / GraphRAG-style（若选中）
  → 4C Dynamic State（若选中；跳过时不回退 default mock）
→ Risk Assessment: Severity + Confidence
→ LLM-primary Constrained Evidence Reasoning（含 provenance manifest）
→ Safety Checker
→ HITL Gate
→ Natural Language Composition
→ Final Gated Briefing
→ Evaluation Record
```

外部 baseline 中立协议：`docs/en/evaluation/fireagent_bench/firebench_interop_v1.md`
就绪门控：`docs/en/evaluation/fireagent_bench/top_tier_readiness_gate.md`

AI Semantic Adapter 就是当前 SAFE-Router Stage-1。它必须发生在 deterministic behavior parsing / input understanding 之前，用于先处理口语化、含混、多意图输入，避免后续 deterministic parser 在原始文本上过早语义切割。它可以输出 normalized scenario、suggested features、evidence query terms、ambiguity notes、LLM input interpretation、consistency check 和 4B evidence signal profile；但它不能决定 required tools、HITL level、degraded mode 或 final routing。

SAFE-Router Stage 2-5 仍然是最终 routing policy authority。Stage-1 LLM input interpreter 只允许改写 query text 以提升口语化输入鲁棒性，必须通过 consistency checker，不能覆盖 deterministic fields，也不能决定 required tools、HITL、degraded mode 或最终输出。

## AI 调用边界

按一个完整 scenario pipeline 计算，当前预期 API 调用次数是：

```text
AI Semantic Adapter / SAFE-Router Stage-1 input LLM: 默认 0 次；`--input-llm-mode api` 时最多 1 次 / scenario
SAFE-Router policy kernel: 0 次
4A / 4B / 4C / Risk: 0 次
LLM-primary Agent Brain: 最多 1 次，仅在 LLM config 可用时触发
Safety Checker / HITL / Composer: 0 次
```

SAFE-Router 300-case 专项评估默认仍然是 router-only evaluation，不调用 AI API。`--input-llm-mode mock` 用 deterministic mock 复现 Stage-1 LLM 接入效果；`--input-llm-mode api` 只用于单独探测真实 API 模式，且 LLM 不拥有 routing authority。

## SAFE-Router 大样本评估分支

本分支将 SAFE-Router 模块级 reference cases 扩展为 **300 条人工构造 routing cases**。

```text
case_count = 300
category_count = 20
cases_per_category = 15
```

数据固定路径为：

```text
tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl
```

评估脚本会从 JSONL 非空行数自动生成 `case_count`。测试文件也会从同一个 reference case 文件动态读取数量，因此后续继续扩展样本时不需要再手动修改测试常量。

Baseline / ablation 设计保持不变：

```text
proposed:
SAFE-Router

baselines:
fixed_all_tools
minimal_keyword_router
legacy_query_router

ablations:
SAFE-Router_ablation_no_input_normalization
SAFE-Router_ablation_no_scenario_classification
SAFE-Router_ablation_no_risk_tagging
SAFE-Router_ablation_no_evidence_requirement_detection
SAFE-Router_ablation_no_module_routing_policy
```

SAFE-Router 评估脚本使用轻量 router-only evaluation payload，不再为每条 reference case 运行完整的下游 evidence retrieval / dynamic tools 路径。

当前三状态复测结果：

| 状态 | feature_accuracy | scenario_tool_f1 | required_decision_f1 | failed_cases |
| --- | ---: | ---: | ---: | ---: |
| 无 4B profile + LLM off | 0.9941 | 0.994 | 0.994 | 9 / 300 |
| 当前 4B profile + LLM off | 1.000 | 1.000 | 1.000 | 0 / 300 |
| 当前 4B profile + Stage-1 LLM mock before behavior parser | 1.000 | 1.000 | 1.000 | 0 / 300 |

这说明当前 4B processed corpus 的 evidence signal profile 对 SAFE-Router 有可量化提升；Stage-1 LLM mock 已按新顺序前置到 behavior parser 之前，在标准集上没有继续抬高指标，也没有削弱安全指标。

## 核心方法

```text
Controlled Static Knowledge Refresh / Scrapy-based Update Pipeline
+ Static Knowledge / KG / GraphRAG-ready Evidence
+ AI Semantic Adapter / SAFE-Router Stage-1 for semantic normalization
+ SAFE-Router / deterministic supervisor policy kernel
+ Action-level GraphRAG Evidence Traceability
+ Dynamic REG / Event-driven Dynamic State
+ Rule-Evidence-State Fusion Risk Assessment
+ LLM-primary Safety-Constrained Agent / HITL
+ Bounded Final Briefing
+ Evaluation / Baseline / Ablation
```

项目关注的问题是：在消防应急辅助决策中，AI 语义辅助、deterministic SAFE-Router、规则、证据、动态状态和安全边界的组合是否能提升复杂自然语言理解、风险判断、证据覆盖、安全阻断、HITL 触发、知识更新可控性、动态不确定性处理和可解释性。

## 当前代码映射

```text
scripts/_core_pipeline.py                         当前 full-pipeline glue
src/fire_agent_demo/agent/semantic_adapter.py     AI Semantic Adapter / SAFE-Router Stage-1
src/fire_agent_demo/safe_router/orchestrator.py   SAFE-Router modular orchestrator
src/fire_agent_demo/safe_router/*.py              Stage-1/2/3/4/5 submodules
src/fire_agent_demo/agent/supervisor.py           SAFE-Router compatibility export
src/fire_agent_demo/agent/llm_brain.py            optional LLM-primary analysis layer
scripts/modules/                                  模块级 review entrypoints
scripts/integration/                              集成运行入口
scripts/evaluation/                               评估 / ablation 入口
tests/evaluation/data/brain_router/               SAFE-Router reference benchmark
```

`admin` 可以保留为展示 / orchestration 工具，但它不再是 scripts 和 tests 的组织中心。

## 推荐运行路线

### 1. SAFE-Router 专项评估

```powershell
python -m unittest discover tests/modules/brain_router -v
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode mock --no-write
```

需要完整 case-level 输出时再加 `--show-cases`。大样本下建议重定向到文件：

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off --show-cases > safe_router_eval_verbose.json
```

### 2. 单模块运行

```powershell
python scripts/modules/01_run_offline_knowledge_foundation.py
python scripts/modules/02_run_static_knowledge_refresh.py
python scripts/modules/03_run_safe_router.py
python scripts/modules/04_run_kg_graphrag_evidence.py
python scripts/modules/05_run_dynamic_state.py
python scripts/modules/06_run_rule_evidence_state_fusion.py
python scripts/modules/07_run_safety_hitl_llm_boundary.py
python scripts/modules/08_run_llm_briefing.py
```

### 3. 统一场景入口（推荐）

`scripts/run_scenario.py` 是一键研究入口。仅允许 `full_system` 与真实 causal re-execution 方法。诊断基线（`llm_only` / `rag_only` / `rule_only`、固定路由、trace intervention 等）请用 `compare_methods.py` / `run_fireagent_bench.py`。持久化永远关闭（`allow_persist=false`），无 `--no-persist` / `--allow-runtime-write`。`--evaluate` 必须配合 `--dataset` 或 `--case-file`，且每条 case 经 `validate_case`；数据集本身即含 Gold，不要传 `--gold`。

场景推理：

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --full
```

Benchmark 评估（canonical cases；无 `--gold`）：

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json
```

Baseline / Diagnostic：

```bash
python scripts/evaluation/fireagent_bench/compare_methods.py \
  --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl \
  --llm-mode mock
```

本项目不训练或微调基础大语言模型。LLM API 仅作为受约束推理组件；后续优化集中于规则与证据资源扩充、系统权重与阈值校准、模块消融和 Benchmark 驱动评估。

正式 artifact freeze 要求干净已提交 HEAD，且不落后于 `main`：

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

`run_scenario.py` 默认：`input_llm_mode=off`、`agent_llm_mode=off`、不写 runtime、`real_world_execution_allowed=false`；未 `--evaluate` 时仅 inference。

### 4. 三层集成运行（legacy-compatible）

```powershell
python scripts/integration/01_run_layer1_module_validation.py
python scripts/integration/02_run_layer2_cross_module_integration.py
python scripts/integration/03_run_layer3_full_pipeline.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
```

`03_run_layer3_full_pipeline.py` 为 **legacy-compatible integration entrypoint**；实验请优先使用 `scripts/run_scenario.py`。

数据集模式（legacy）：

```powershell
python scripts/integration/03_run_layer3_full_pipeline.py --dataset data/evaluation/scenario_matrix_v1.jsonl --limit 10
```

### 5. 其他评估运行

```powershell
python scripts/evaluation/01_run_scenario_matrix.py
python scripts/evaluation/02_run_ablation.py
python scripts/evaluation/03_export_evaluation_report.py
```

## 测试命令

```powershell
python -m compileall src scripts tests
python -m unittest discover tests/modules/brain_router -v
python -m unittest discover tests/modules -v
python -m unittest discover tests/integration -v
python -m unittest discover tests/evaluation -v
python -m unittest discover tests -v
```

## 文档索引

当前中文主文档从这里开始：

- [中文文档索引](docs/zh-CN/README.md)
- [项目概览](docs/zh-CN/00-项目概览.md)
- [系统架构](docs/zh-CN/01-系统架构.md)
- [AI Semantic Adapter 专项说明](docs/zh-CN/专项突破日志/04-AI-Semantic-Adapter.md)
- [方法论与研究叙事](docs/zh-CN/02-方法论与研究叙事.md)
- [创新点与模块映射](docs/zh-CN/03-创新点与模块映射.md)
- [运行测试与下一步计划](docs/zh-CN/04-运行测试与下一步计划.md)
- [复现 / freeze](docs/en/evaluation/fireagent_bench/reproducibility.md)
- [顶刊就绪门控](docs/en/evaluation/fireagent_bench/top_tier_readiness_gate.md)

## 安全边界

当前允许：

```text
local module execution
local integration execution
local scenario matrix evaluation
module-specific SAFE-Router evaluation
local ablation evaluation
local evaluation report generation
```

当前不允许：

```text
真实应急执行
真实调度
真实传感器控制
LLM 最终决策
SAFE-Router 最终决策
AI Semantic Adapter 最终路由权
未确认覆盖 stable processed assets
```

核心原则：

```text
AI 可以辅助语义整理。
SAFE-Router 基于显式 policy 做最终 routing。
Stage-1 LLM input interpreter 只能做受控输入归一化，且必须通过 consistency checker。
法规与 SOP 结论必须来自 4B retrieved evidence，不能来自模型记忆。
最终 briefing 必须经过 safety-gated 且保持非执行属性。
```

## 下一阶段

当前优先保持 SAFE-Router 300-case evaluation 稳定，并把 4B evidence signal profile 作为主线输入画像能力保留。Stage-1 LLM input interpreter 可以继续作为受控对照组评估；在没有新增脏输入 benchmark 证明收益前，默认仍保持 `off`。
