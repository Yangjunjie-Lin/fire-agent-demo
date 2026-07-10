# 消防应急智能体研究原型

[English](README.md) | 中文说明

面向消防应急辅助决策的 **Rule-Evidence-State Fusion with SAFE-Router and Safety-Constrained Agent** 研究原型（非生产指挥系统）。

> 本项目仅用于研究与本地实验，不授权任何真实世界应急执行、现场设备控制或自动化应急响应。

本项目不训练或微调基础大语言模型。LLM API 仅作为受约束推理组件；后续优化集中于规则与证据资源扩充、系统权重与阈值校准、模块消融和 Benchmark 驱动评估。

## 架构

Route-first 主线：场景输入 → SAFE-Router Stage 1–5 → 按需执行 4A/4B/4C → 风险评估 → 受约束 LLM 推理 → Safety / HITL → Final Gated Briefing → Evaluation Record。

架构源文档（唯一权威）：[`docs/zh-CN/01-系统架构.md`](docs/zh-CN/01-系统架构.md)。英文索引：[`docs/en/README.md`](docs/en/README.md)。

## 安全边界

| 约束 | 取值 |
| --- | --- |
| `real_world_execution_allowed` | 恒为 `false` |
| 基础模型微调 | 不在项目范围 |
| LLM 使用 | 仅 API 推理，且经安全门控 |
| 持久化默认 | 关闭（`allow_persist=false`） |

## 运行

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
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
  --llm-mode mock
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

要求干净已提交 HEAD，且不落后于 `main`。

## 文档

| 文档 | 链接 |
| --- | --- |
| 中文索引 | [docs/zh-CN/README.md](docs/zh-CN/README.md) |
| 英文索引 | [docs/en/README.md](docs/en/README.md) |
| 系统架构 | [docs/zh-CN/01-系统架构.md](docs/zh-CN/01-系统架构.md) |
| 运行与测试 | [docs/zh-CN/04-运行与测试.md](docs/zh-CN/04-运行与测试.md) |
| 评估与复现 | [docs/zh-CN/05-评估与复现.md](docs/zh-CN/05-评估与复现.md) |
| 脚本说明 | [scripts/README.md](scripts/README.md) |

## 就绪摘要

| 项 | 状态 |
| --- | --- |
| 统一场景入口 | `scripts/run_scenario.py` |
| Route-first 管线 | 已实现 |
| FireAgent-Bench + interop | 见 `docs/en/evaluation/fireagent_bench/` |
| 正式 artifact freeze | `fireagent_bench/reproduce_paper_artifacts.py` |
| 真实世界执行 | 禁用 |
| 基础模型训练 | 不在范围 |
