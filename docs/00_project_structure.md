# 项目结构与使用说明

> 迁移提示：新的双语文档入口见 [docs/README.md](README.md)，系统架构说明见 [docs/zh-CN/01-系统架构.md](zh-CN/01-系统架构.md) 和 [docs/en/01-architecture.md](en/01-architecture.md)。本文保留为早期结构说明。

本文档说明当前仓库的目录职责、推荐使用方式和后续扩展位置。当前项目已经完成在线流程图中的 1-4 部分，后续 5-10 部分应在现有分层上继续扩展。

## 总体结构

```text
fire-agent-demo/
├── README.md                  # 项目总览、快速开始和开发规划
├── requirements.txt           # Python 依赖
├── app.py                     # 预留应用入口
├── docs/                      # 说明文档
├── data/                      # 原始、中间、processed 数据资产
├── schemas/                   # JSON Schema
├── scrapers/                  # Scrapy 采集工程
├── scripts/                   # 数据构建脚本和 demo 脚本
├── src/fire_agent_demo/       # 核心 Python 包
├── tests/                     # 单元测试和集成测试
└── notebooks/                 # 探索性 notebook 预留目录
```

## 源码分层

```text
src/fire_agent_demo/
├── input/
│   └── scenario_parser.py
├── agent/
│   └── behavior.py
├── knowledge/
│   ├── rule_matcher.py
│   └── evidence_retriever.py
├── tools/
│   ├── tool_runner.py
│   └── dynamic_kg.py
├── foundation/
│   ├── data_pipeline.py
│   ├── database.py
│   ├── kg_builder.py
│   └── ocr_pipeline.py
├── paths.py
└── *.py
```

各层职责：

| 分层 | 当前职责 | 对应流程图 |
| --- | --- | --- |
| `input/` | 现场文本解析、火情/烟雾/人员/通道状态抽取 | 1-2 |
| `agent/` | Query Router、Risk Assessor、demo 编排 | 3 |
| `knowledge/` | 4A 规则匹配、4B evidence 检索、KG triples 扩展 | 4A / 4B |
| `tools/` | 4C mock tools、动态状态 TTL、Dynamic KG update | 4C |
| `foundation/` | 数据采集后的抽取、清洗、OCR、数据库和候选 KG 构建 | 数据底座 |
| `paths.py` | 项目根目录、数据目录和 processed 路径常量 | 共享基础 |

`src/fire_agent_demo/*.py` 根目录下的同名文件是兼容 wrapper，用于保证旧代码仍可执行，例如：

```python
from fire_agent_demo.rule_matcher import match_rules
```

新代码建议直接引用分层模块：

```python
from fire_agent_demo.knowledge.rule_matcher import match_rules
from fire_agent_demo.tools.tool_runner import run_tools
```

## 脚本分组

```text
scripts/
├── pipeline/
│   ├── 00_ocr_scanned_pdfs.py
│   ├── 01_extract_text.py
│   ├── 02_clean_chunks.py
│   ├── 03_build_database.py
│   ├── 04_build_candidate_kg.py
│   ├── 05_export_clean_text.py
│   ├── 06_validate_clean_corpus.py
│   ├── 07_build_processed_data.py
│   └── run_data_pipeline.py
├── demo/
│   ├── 10_demo_behavior.py
│   ├── 11_demo_rule_matcher.py
│   ├── 12_demo_evidence_retriever.py
│   └── 13_demo_tool_runner.py
├── _compat.py
└── *.py
```

推荐使用新路径：

```powershell
python scripts/demo/10_demo_behavior.py "商场三层起火，有人员被困且出口堵塞，请查询处置流程和当前通道"
python scripts/pipeline/run_data_pipeline.py
```

旧路径仍可使用：

```powershell
python scripts/demo/10_demo_behavior.py
python scripts/pipeline/run_data_pipeline.py
```

## 数据目录

```text
data/
├── raw/          # 原始 PDF / HTML / TXT，通常不提交
├── interim/      # 抽取、OCR、清洗、chunk 等中间产物，通常不提交
├── processed/    # 当前 demo 直接调用的数据资产
├── indexes/      # 可重建索引，通常不提交
└── examples/     # 可选示例数据
```

当前建议提交并作为 milestone 保留的是：

```text
data/processed/4A_cag_rules/
data/processed/4B_fire_kg_graphrag/
data/processed/4C_dynamic_tools/
```

不建议提交的是：

```text
data/raw/
data/interim/
data/indexes/
data/processed/fire_agent.db
```

## 常用命令

安装依赖：

```powershell
python -m pip install -r requirements.txt
```

运行完整 demo：

```powershell
python scripts/demo/10_demo_behavior.py "购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，东侧疏散通道被杂物堵塞。"
```

重新构建数据底座：

```powershell
python scripts/pipeline/00_ocr_scanned_pdfs.py
python scripts/pipeline/run_data_pipeline.py
python scripts/pipeline/06_validate_clean_corpus.py
python scripts/pipeline/07_build_processed_data.py
```

运行测试：

```powershell
python -m unittest discover -s tests -v
```

## 后续扩展位置

后续第 5-10 步建议按以下方式落位：

| 规划阶段 | 建议落位 |
| --- | --- |
| Agent Brain：任务协同、证据融合、态势推理 | `src/fire_agent_demo/agent/` |
| 候选方案生成 | `src/fire_agent_demo/agent/` 或新增 `response/` |
| Safety Checker 强制校验 | 新增 `src/fire_agent_demo/safety/` |
| Human-in-the-loop 人工确认 | 新增 `src/fire_agent_demo/review/` |
| 输出与执行层 | 新增 `src/fire_agent_demo/output/` |
| 反馈更新层 | `src/fire_agent_demo/tools/` 与 `foundation/` 协作扩展 |
| 前端 demo | 新增 `frontend/` 或 `app/` |

原则是：先保持确定性、可测试、可追溯，再逐步接入 LLM、向量索引、GraphRAG 路径检索和前端展示。

