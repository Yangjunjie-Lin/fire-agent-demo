# 消防应急智能体研究原型

[English](README.md) | 中文说明

本项目是一个面向消防应急辅助决策的 **Rule-Evidence-State Fusion + Safety-Constrained Agent** research prototype。

> 本项目仅用于研究与本地实验，不授权任何真实世界应急执行。

## 当前主线

当前项目已经从“多 demo 展示”收敛为 run-oriented research pipeline：

```text
核心模块运行 → 三层集成运行 → 场景集评估 → 消融实验 → 评估报告
```

主线入口：

```text
scripts/_core_pipeline.py
scripts/modules/
scripts/integration/
scripts/evaluation/
```

测试入口：

```text
tests/modules/
tests/integration/
tests/evaluation/
```

`admin` 可以保留为展示 / orchestration 工具，但它不再是 scripts 和 tests 的组织中心。

## 核心方法

```text
Static Knowledge / KG / GraphRAG-ready Evidence
+ Dynamic REG / Dynamic State
+ Rule-Evidence-State Fusion
+ Safety-Constrained Agent / HITL
+ Evaluation / Ablation
```

项目关注的问题是：在消防应急辅助决策中，规则、证据、动态状态和安全边界的组合是否能提升风险判断、证据覆盖、安全阻断、HITL 触发和可解释性。

## 推荐运行路线

### 1. 单模块运行

```powershell
python scripts/modules/01_run_offline_knowledge_foundation.py
python scripts/modules/02_run_static_knowledge_refresh.py
python scripts/modules/03_run_kg_graphrag_evidence.py
python scripts/modules/04_run_dynamic_state.py
python scripts/modules/05_run_rule_evidence_state_fusion.py
python scripts/modules/06_run_safety_hitl_llm_boundary.py
python scripts/modules/07_run_llm_briefing.py
```

### 2. 三层集成运行

```powershell
python scripts/integration/01_run_layer1_module_validation.py
python scripts/integration/02_run_layer2_cross_module_integration.py
python scripts/integration/03_run_layer3_full_pipeline.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
```

数据集模式：

```powershell
python scripts/integration/03_run_layer3_full_pipeline.py --dataset data/evaluation/scenario_matrix_v1.jsonl --limit 10
```

### 3. 评估运行

```powershell
python scripts/evaluation/01_run_scenario_matrix.py
python scripts/evaluation/02_run_ablation.py
python scripts/evaluation/03_export_evaluation_report.py
```

## 测试命令

```powershell
python -m compileall src scripts tests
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
- [方法论与创新点](docs/zh-CN/02-方法论与创新点.md)
- [运行测试与下一步计划](docs/zh-CN/03-运行测试与下一步计划.md)

## 安全边界

当前允许：

```text
local module execution
local integration execution
local scenario matrix evaluation
local ablation evaluation
local evaluation report generation
```

当前不允许：

```text
真实应急执行
真实调度
真实传感器控制
LLM 最终决策
未确认覆盖 stable processed assets
```

核心原则：

```text
research pipeline execution enabled
external operational execution disabled
```

## 下一阶段

下一阶段不是继续堆 demo，而是：

```text
Evaluation-driven Module Repair and Dataset Validation
```

优先级：

1. 确认所有 module scripts 直接或间接走 `_core_pipeline.py`。
2. 跑通 Layer 3 单场景。
3. 跑通 dataset mode。
4. 跑通 scenario matrix。
5. 跑通 ablation。
6. 根据评估失败点修复具体模块。
7. 再导出 evaluation report。
