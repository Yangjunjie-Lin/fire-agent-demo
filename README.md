# 消防应急 Agent Demo

本项目是一个面向消防应急场景的 **KG + GraphRAG + Agent** 原型系统。当前阶段采用 **data-first** 路线：先构建干净、可追溯、可被 Agent 调用的数据底座，再逐步实现 Query Router、GraphRAG retrieval、Safety Checker 和前端展示。
---

## 1. 项目目标

本项目希望构建一个小型消防应急智能体 demo，使系统能够根据现场输入，调用法规规则、事故案例、SOP 流程和模拟动态工具数据，输出带证据来源的风险判断和建议动作。

当前重点关注：

1. 现场输入理解；
2. 信息抽取与结构化；
3. Query Router 与风险评估；
4. 4A 稳定规则库调用；
5. 4B Fire KG / GraphRAG 证据检索；
6. 4C Dynamic Tools mock 数据调用；
7. 输出带证据来源和人工确认标记的结构化结果。

---

## 2. 当前状态

当前仓库已完成 `processed_v2` 数据底座构建。

已完成内容包括：

* 消防法规、事故报告、SOP / ERP / CERT 文档采集；
* PDF / HTML 文本抽取；
* 扫描件 OCR；
* 文档清洗与 chunk 切分；
* 清洗语料完整性校验；
* 4A CAG / Prefix Cache 规则数据生成；
* 4B Fire KG + GraphRAG-ready 数据生成；
* 4C Dynamic Tools mock 数据生成；
* 初步 deterministic demo behavior。

当前 `processed_v2` 统计结果：

```text
evidence_chunk_count: 1603
stable_rule_count: 250
safety_constraint_count: 120
sop_template_count: 100
entity_count: 90
relation_count: 6
triple_count: 359

unknown_chunk_count: 0
null_title_chunk_count: 0
long_rule_count_over_350_chars: 0
```

这意味着当前项目已经从原始 PDF / HTML / OCR 数据，构建到了可被 demo 调用的 processed 数据资产。

---

## 3. 系统思路

当前 demo 按照 4A / 4B / 4C 构建数据基础。

```text
现场输入
  ↓
Query Router / Risk Assessor
  ↓
调用 4A 稳定规则
调用 4B Fire KG + GraphRAG evidence
调用 4C Dynamic Tools mock data
  ↓
输出风险等级、命中规则、证据来源、建议动作、人工确认项
```

### 4A: CAG / Prefix Cache Rules

4A 存放相对稳定、可复用的消防规则、禁止行为、安全约束和 SOP 模板。

典型内容包括：

* 消防安全职责；
* 疏散通道、安全出口、消防车通道相关规则；
* 禁止堵塞、占用、封闭消防通道；
* 火灾时报警、疏散、初起火灾扑救等规则；
* SOP / ERP 中可复用的响应流程。

### 4B: Fire KG + GraphRAG

4B 存放证据 chunks、候选实体、候选关系和候选三元组，用于支持基于证据的检索和推理。

典型内容包括：

* 法规 evidence chunks；
* SOP evidence chunks；
* 事故调查报告 evidence chunks；
* Fire KG entities；
* Fire KG relations；
* Fire KG triples；
* KG metadata 和质量报告。

### 4C: Dynamic KG + Tools

4C 存放模拟动态数据和工具注册表，用于模拟真实火场中的动态状态查询。

当前 mock tools 包括：

* 传感器状态；
* 建筑布局；
* 通道状态；
* 应急资源状态；
* 装备状态；
* tool registry。

---

## 4. 快速开始

### 4.1 安装依赖

```powershell
python -m pip install -r requirements.txt
```

### 4.2 从原始数据重新构建

如需从 `data/raw/` 重新构建数据底座，可以按顺序运行：

```powershell
python scripts/00_ocr_scanned_pdfs.py
python scripts/run_data_pipeline.py
python scripts/06_validate_clean_corpus.py
python scripts/07_build_processed_data.py
```

其中：

```text
00_ocr_scanned_pdfs.py        对扫描 PDF 执行 OCR
run_data_pipeline.py          执行文本抽取、清洗、chunk、数据库构建等流程
06_validate_clean_corpus.py   校验清洗语料完整性
07_build_processed_data.py    生成 4A / 4B / 4C processed_v2 数据资产
```

### 4.3 运行 demo

```powershell
python scripts/10_demo_behavior.py "商场三层起火，有人员被困且出口堵塞，请查询处置流程和当前通道"
```

示例输入：

```text
购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，东侧疏散通道被杂物堵塞。
```

期望输出包括：

```text
风险等级
命中的 4A 规则
相关 4B evidence chunks
相关 KG triples
调用的 4C mock tools
建议动作
需要人工确认的事项
证据来源 ID
```

### 4.4 运行测试

```powershell
python -m unittest discover -s tests -v
```

---

## 5. 项目结构

```text
fire-agent-demo/
│
├── app.py
├── README.md
├── requirements.txt
├── .gitignore
│
├── docs/
│   ├── 05_data_foundation.md
│   └── 06_multilingual_strategy.md
│
├── data/
│   ├── raw/
│   │   ├── regulations/
│   │   ├── sop/
│   │   ├── cases/
│   │   └── structured_incidents/
│   │
│   ├── interim/
│   │   ├── extracted_text/
│   │   ├── cleaned_chunks/
│   │   ├── cleaned_documents/
│   │   ├── ocr_text/
│   │   ├── entity_candidates/
│   │   ├── relation_candidates/
│   │   └── case_summaries/
│   │
│   ├── processed/
│   │   ├── fire_agent.db
│   │   │
│   │   ├── 4A_cag_rules/
│   │   │   ├── stable_rules.jsonl
│   │   │   ├── safety_constraints.jsonl
│   │   │   └── sop_templates.jsonl
│   │   │
│   │   ├── 4B_fire_kg_graphrag/
│   │   │   ├── evidence_chunks.jsonl
│   │   │   ├── entities.jsonl
│   │   │   ├── relations.jsonl
│   │   │   ├── triples.jsonl
│   │   │   ├── kg_metadata.json
│   │   │   └── processed_quality_report.json
│   │   │
│   │   └── 4C_dynamic_tools/
│   │       ├── sensor_demo.json
│   │       ├── building_layout_demo.json
│   │       ├── route_status_demo.json
│   │       ├── resource_status_demo.json
│   │       ├── equipment_status_demo.json
│   │       └── tool_registry.json
│   │
│   ├── indexes/
│   │   ├── vector_index/
│   │   └── graph_index/
│   │
│   └── examples/
│
├── schemas/
│   ├── chunk_translation.schema.json
│   ├── entity.schema.json
│   ├── evidence_chunk.schema.json
│   ├── incident_input.schema.json
│   └── relation.schema.json
│
├── scrapers/
│   └── fire_scraper/
│       └── fire_scraper/
│           └── spiders/
│               ├── mem_policy_spider.py
│               ├── mem_accident_spider.py
│               └── scdf_spider.py
│
├── scripts/
│   ├── 00_ocr_scanned_pdfs.py
│   ├── 01_extract_text.py
│   ├── 02_clean_chunks.py
│   ├── 03_build_database.py
│   ├── 04_build_candidate_kg.py
│   ├── 05_export_clean_text.py
│   ├── 06_validate_clean_corpus.py
│   ├── 07_build_processed_data.py
│   ├── 10_demo_behavior.py
│   └── run_data_pipeline.py
│
├── src/
│   └── fire_agent_demo/
│       ├── behavior.py
│       ├── database.py
│       ├── data_pipeline.py
│       ├── kg_builder.py
│       ├── ocr_pipeline.py
│       └── __init__.py
│
├── tests/
│   └── test_data_foundation.py
│
└── notebooks/
```

---

## 6. 数据目录说明

本项目采用数据生命周期结构：

```text
raw → interim → processed → indexes / examples
```

### 6.1 `data/raw/`

`data/raw/` 存放原始下载或收集的数据，包括 PDF、HTML、TXT 等。

主要内容：

```text
data/raw/regulations/   消防法律、法规、规范和官方政策文件
data/raw/sop/           SCDF ERP / CERT / SOP 文件
data/raw/cases/         火灾事故调查报告和整改评估报告
```

原则：

```text
raw 数据只作为原始来源保存，不应手动修改。
raw 数据通常不提交到 GitHub。
```

### 6.2 `data/interim/`

`data/interim/` 存放处理中间产物。

主要内容：

```text
data/interim/extracted_text/     documents.jsonl 和 pages.jsonl
data/interim/cleaned_chunks/     chunks.jsonl 和 quality_report.json
data/interim/cleaned_documents/  清洗后的全文导出和 audit_report.json
data/interim/ocr_text/           OCR 结果
```

原则：

```text
interim 数据可以由 raw 和 scripts 重新生成。
interim 数据通常不提交到 GitHub。
```

### 6.3 `data/processed/`

`data/processed/` 存放当前 demo 可直接调用的数据资产。

当前建议将以下目录提交到 GitHub：

```text
data/processed/4A_cag_rules/
data/processed/4B_fire_kg_graphrag/
data/processed/4C_dynamic_tools/
```

当前不建议提交：

```text
data/processed/fire_agent.db
data/indexes/
```

原因是数据库和索引属于可重建产物，文件可能较大，也容易因环境不同产生差异。

---

## 7. Processed 数据资产

### 7.1 4A CAG / Prefix Cache Rules

路径：

```text
data/processed/4A_cag_rules/
```

文件说明：

| 文件                         | 说明                       |
| -------------------------- | ------------------------ |
| `stable_rules.jsonl`       | 从法规和 SOP 中抽取的稳定规则候选      |
| `safety_constraints.jsonl` | 高优先级安全约束候选，例如禁止、不得、不应类规则 |
| `sop_templates.jsonl`      | SOP / ERP 中可复用的应急响应步骤模板  |

当前数量：

```text
stable_rule_count: 250
safety_constraint_count: 120
sop_template_count: 100
```

注意：这些规则目前是候选规则，仍需要人工 review 后才能作为高可信规则使用。

### 7.2 4B Fire KG + GraphRAG

路径：

```text
data/processed/4B_fire_kg_graphrag/
```

文件说明：

| 文件                              | 说明                  |
| ------------------------------- | ------------------- |
| `evidence_chunks.jsonl`         | GraphRAG 检索使用的证据文本块 |
| `entities.jsonl`                | 候选实体节点              |
| `relations.jsonl`               | 候选关系类型              |
| `triples.jsonl`                 | 候选 KG 三元组           |
| `kg_metadata.json`              | 数据版本、数量统计和生成时间      |
| `processed_quality_report.json` | processed 阶段质量报告    |

当前数量：

```text
evidence_chunk_count: 1603
entity_count: 90
relation_count: 6
triple_count: 359
```

当前关系类型包括：

```text
has_recommendation
has_problem
requires_action
requires_status
has_cause
has_responsibility
```

### 7.3 4C Dynamic Tools

路径：

```text
data/processed/4C_dynamic_tools/
```

文件说明：

| 文件                           | 说明                      |
| ---------------------------- | ----------------------- |
| `sensor_demo.json`           | 模拟传感器状态，例如温度、烟雾、CO、火焰检测 |
| `building_layout_demo.json`  | 模拟建筑布局和高风险区域            |
| `route_status_demo.json`     | 模拟通道、出口和堵塞状态            |
| `resource_status_demo.json`  | 模拟消防、医疗、水源和通信资源状态       |
| `equipment_status_demo.json` | 模拟装备和建筑消防系统状态           |
| `tool_registry.json`         | mock tools 注册表          |

---

## 8. 数据构建流程

完整数据构建流程如下：

```text
data/raw/
  ↓
00_ocr_scanned_pdfs.py
  ↓
01_extract_text.py
  ↓
02_clean_chunks.py
  ↓
03_build_database.py
  ↓
04_build_candidate_kg.py
  ↓
05_export_clean_text.py
  ↓
06_validate_clean_corpus.py
  ↓
07_build_processed_data.py
  ↓
data/processed/4A / 4B / 4C
```

常用命令：

```powershell
python scripts/00_ocr_scanned_pdfs.py
python scripts/run_data_pipeline.py
python scripts/06_validate_clean_corpus.py
python scripts/07_build_processed_data.py
```

当前清洗语料校验结果摘要：

```text
integrity_check: ok
foreign_key_errors: 0
exported_documents: 37
database_chunks: 1611
missing_files: []
hash_mismatches: []
needs_ocr: 0
needs_attachment: 0
status: pass_with_review
```

---

## 9. GitHub 提交策略

本项目建议采用以下 GitHub 提交策略：

### 建议提交

```text
README.md
.gitignore
requirements.txt
app.py

docs/
schemas/
scripts/
src/
tests/
scrapers/

data/processed/4A_cag_rules/
data/processed/4B_fire_kg_graphrag/
data/processed/4C_dynamic_tools/
```

### 不建议提交

```text
data/raw/
data/interim/
data/indexes/
data/processed/fire_agent.db

__pycache__/
.scrapy/
.pytest_cache/
.venv/
```

原因：

```text
raw 文件通常较大，且可以重新下载或重新抽取；
interim 文件是中间产物，可以重建；
indexes 和数据库是生成产物，可以重建；
processed_v2 是当前阶段核心数据资产，建议提交作为 milestone。
```

---

## 10. 当前限制

当前项目仍有以下限制：

1. 当前 KG 和规则均为候选结果，尚未经过完整人工审核；
2. 当前 GraphRAG 还未接入真正的向量索引或 LLM reasoning；
3. 当前动态工具为 mock 数据，不连接真实传感器或真实建筑系统；
4. 当前 demo 输出不能作为真实消防应急处置依据；
5. 当前数据以中英文混合为主，后续需要加强中文输入到英文 evidence 的 query expansion；
6. 当前规则抽取主要基于关键词和确定性逻辑，后续可以加入 LLM-assisted extraction 和 human review。

---

## 11. 下一步计划

近期计划：

1. 完善 `scripts/10_demo_behavior.py`；
2. 让 demo 能够完成输入场景 → 规则匹配 → evidence 检索 → tools 调用 → 结构化输出；
3. 增加 rule matcher；
4. 增加 simple evidence retriever；
5. 增加 tool runner；
6. 增加 Safety Checker；
7. 增加 demo case 和 expected output；
8. 后续接入向量索引、GraphRAG 路径检索和 LLM。

长期计划：

1. 完善 Fire KG schema；
2. 建立更稳定的实体和关系抽取流程；
3. 增加人工 review 标注；
4. 接入 Neo4j / NetworkX / vector database；
5. 构建前端 demo；
6. 支持更多消防法规、SOP 和事故案例；
7. 探索 CAG / Prefix KV cache 在稳定知识调用中的作用。

---

## 12. 项目定位

本项目当前定位是：

```text
消防应急 Agent 的数据底座与最小可运行 demo
```

而不是：

```text
完整真实消防指挥系统
真实火场自动决策系统
视频火灾识别系统
生产级应急调度系统
```

当前最重要的成果是：

```text
已将法规、SOP 和事故报告从原始 PDF / HTML / OCR 数据，
转化为可被 Agent 调用的 processed_v2 数据资产。
```
