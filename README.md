# 消防应急 Agent Demo

## 项目目标
构建一个小型消防应急智能 Agent Demo，重点关注：
1. 现场输入
2. 信息抽取与结构化
3. 查询路由与风险评估
4. Fire KG / GraphRAG / Dynamic tools 检索

## 已实现基础（步骤 1-4）

当前仓库已经包含一套可复现的原始 PDF/HTML 文本抽取流程、
带质量意识的证据切块流程、SQLite 文档 / Fire-KG 存储、
带证据支撑的初始图谱，以及确定性的 Query Router + Risk Assessor。
数据模型和安全边界请见 [`docs/05_data_foundation.md`](docs/05_data_foundation.md)。

```powershell
python -m pip install -r requirements.txt
python scripts/00_ocr_scanned_pdfs.py
python scripts/run_data_pipeline.py
python scripts/10_demo_behavior.py "商场三层起火，有人员被困且出口堵塞，请查询处置流程和当前通道"
python -m unittest discover -s tests -v
```

生成的数据会写入 `data/interim/` 和
`data/processed/fire_agent.db`；这些产物会被 Git 有意忽略，
因为它们可以从 `data/raw/` 重新构建。

## 项目结构

本仓库采用 data-first 的项目结构。
当前阶段重点是在开发完整 Agent 系统之前，先构建 **4A CAG / Prefix Cache**、**4B Fire KG + GraphRAG** 和 **4C Dynamic KG + Tools** 所需的数据基础。

```text
fire-agent-demo/
│
├── README.md
├── .gitignore
├── requirements.txt
├── .env.example
│
├── docs/
│   ├── 00_project_goal.md
│   ├── 01_4abc_data_plan.md
│   ├── 02_kg_schema.md
│   ├── 03_rule_schema.md
│   ├── 04_tool_schema.md
│   └── weekly_log.md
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
│   │   ├── entity_candidates/
│   │   ├── relation_candidates/
│   │   └── case_summaries/
│   │
│   ├── processed/
│   │   ├── 4A_cag_rules/
│   │   │   ├── stable_rules.json
│   │   │   ├── safety_constraints.json
│   │   │   ├── sop_templates.json
│   │   │   └── output_templates.json
│   │   │
│   │   ├── 4B_fire_kg_graphrag/
│   │   │   ├── entities.json
│   │   │   ├── relations.json
│   │   │   ├── triples.json
│   │   │   ├── evidence_chunks.json
│   │   │   ├── citation_edges.json
│   │   │   └── kg_metadata.json
│   │   │
│   │   └── 4C_dynamic_tools/
│   │       ├── sensor_demo.json
│   │       ├── building_layout_demo.json
│   │       ├── resource_status_demo.json
│   │       ├── route_status_demo.json
│   │       ├── equipment_status_demo.json
│   │       └── tool_registry.json
│   │
│   ├── indexes/
│   │   ├── vector_index/
│   │   └── graph_index/
│   │
│   └── examples/
│       ├── demo_inputs.json
│       ├── expected_outputs.json
│       └── mall_electrical_fire_scenario.json
│
├── schemas/
│   ├── rule.schema.json
│   ├── entity.schema.json
│   ├── relation.schema.json
│   ├── triple.schema.json
│   ├── evidence_chunk.schema.json
│   ├── dynamic_state.schema.json
│   └── tool.schema.json
│
├── scripts/
│   ├── 01_extract_text.py
│   ├── 02_clean_chunks.py
│   ├── 03_build_stable_rules.py
│   ├── 04_build_kg_entities.py
│   ├── 05_build_kg_triples.py
│   ├── 06_build_evidence_chunks.py
│   ├── 07_build_mock_tools_data.py
│   ├── 08_validate_data.py
│   └── 09_build_indexes.py
│
├── src/
│   └── fire_agent_demo/
│       ├── __init__.py
│       ├── rule_matcher.py
│       ├── kg_loader.py
│       ├── graph_retriever.py
│       ├── tool_runner.py
│       └── demo_runner.py
│
├── tests/
│   ├── test_rules.py
│   ├── test_kg_schema.py
│   ├── test_tools.py
│   └── test_demo_runner.py
│
└── notebooks/
    ├── 01_data_exploration.ipynb
    ├── 02_kg_prototype.ipynb
    └── 03_demo_query_test.ipynb
```

---

## 文件夹说明

### `docs/`

`docs/` 文件夹用于存放项目设计文档和研究笔记。

| 文件                   | 用途                                                                                                |
| ---------------------- | --------------------------------------------------------------------------------------------------- |
| `00_project_goal.md`   | 描述整体研究目标、当前范围，以及为什么第一个 Demo 聚焦于 4A / 4B / 4C。                            |
| `01_4abc_data_plan.md` | 说明 4A、4B 和 4C 分别使用哪些数据集，以及哪些数据集推迟到后续阶段。                              |
| `02_kg_schema.md`      | 定义 Fire KG schema，包括实体类型、关系类型和示例三元组。                                           |
| `03_rule_schema.md`    | 定义 4A CAG / Prefix Cache 使用的稳定规则格式。                                                     |
| `04_tool_schema.md`    | 定义 4C Dynamic KG + Tools 使用的 mock tools 和动态状态数据格式。                                  |
| `weekly_log.md`        | 用于组会和导师沟通的每周研究进展记录。                                                             |

---

### `data/`

`data/` 文件夹采用数据生命周期结构：

```text
raw → interim → processed → indexes / examples
```

#### `data/raw/`

存放原始下载或收集的数据。
原始数据不应被手动修改。

| 子文件夹                 | 用途                                                                       |
| ------------------------ | -------------------------------------------------------------------------- |
| `regulations/`           | 原始消防法律、法规、规范和官方政策文件。                                   |
| `sop/`                   | 原始应急响应预案、SOP、CERT 文件和处置流程。                               |
| `cases/`                 | 原始事故调查报告和火灾 / 应急案例报告。                                    |
| `structured_incidents/`  | 结构化事故数据集或小样本，例如 NFIRS samples。                             |

#### `data/interim/`

存放数据处理过程中生成的中间数据。

| 子文件夹                 | 用途                                                                                           |
| ------------------------ | ---------------------------------------------------------------------------------------------- |
| `extracted_text/`        | 从 PDF、HTML、DOCX 或其他原始来源中抽取出的纯文本。                                            |
| `cleaned_chunks/`        | 经过清洗和分段、可用于证据检索的文本块。                                                       |
| `entity_candidates/`     | 从法规、SOP 和案例中抽取出的候选实体。                                                         |
| `relation_candidates/`   | 最终验证前的候选知识图谱关系。                                                                 |
| `case_summaries/`        | 事故报告的结构化摘要，包括原因、风险、问题和整改建议。                                         |

#### `data/processed/`

存放可以被 Demo 系统直接使用的最终数据资产。

##### `data/processed/4A_cag_rules/`

该文件夹存放 **4A CAG / Prefix Cache** 使用的稳定规则和可复用安全知识。

| 文件                      | 用途                                                                                       |
| ------------------------- | ------------------------------------------------------------------------------------------ |
| `stable_rules.json`       | 稳定消防安全规则、禁止行为、SOP 摘要和基于场景的约束。                                     |
| `safety_constraints.json` | 高优先级安全约束，例如需要人工确认的规则。                                                 |
| `sop_templates.json`      | 典型场景下可复用的应急响应模板。                                                           |
| `output_templates.json`   | 基于证据回答时使用的标准输出格式。                                                         |

##### `data/processed/4B_fire_kg_graphrag/`

该文件夹存放 Fire KG 和 GraphRAG-ready 数据。

| 文件                   | 用途                                                                                                     |
| ---------------------- | -------------------------------------------------------------------------------------------------------- |
| `entities.json`        | Fire KG 中的实体节点，例如火灾类型、危险源、设备、行动、地点、规则和案例。                              |
| `relations.json`       | 关系 schema，定义允许的关系类型及其合法的头实体 / 尾实体类型。                                           |
| `triples.json`         | 以 head-relation-tail 形式表示的知识图谱三元组。                                                         |
| `evidence_chunks.json` | 来自法规、SOP 和案例的证据文本块，用于 GraphRAG 检索。                                                   |
| `citation_edges.json`  | 证据块、法规和案例之间的引用或参考链接。                                                                 |
| `kg_metadata.json`     | KG 元数据，包括版本、来源列表、实体数量、三元组数量和更新时间。                                          |

##### `data/processed/4C_dynamic_tools/`

该文件夹存放 **4C Dynamic KG + Tools** 使用的 mock 动态数据和工具定义。

| 文件                         | 用途                                                                                                   |
| ---------------------------- | ------------------------------------------------------------------------------------------------------ |
| `sensor_demo.json`           | 模拟传感器数据，例如温度、烟雾浓度、CO 浓度、时间戳和 TTL。                                           |
| `building_layout_demo.json`  | 模拟建筑结构，包括楼层、区域、楼梯、出口和防火分区。                                                   |
| `resource_status_demo.json`  | 模拟应急资源，例如队伍、消防车、SCBA 装备和泡沫单元。                                                  |
| `route_status_demo.json`     | 模拟通道状态，包括被堵塞路线、可用出口和未知通道。                                                     |
| `equipment_status_demo.json` | 模拟消防设施状态，例如灭火器、消火栓、报警器和喷淋系统。                                               |
| `tool_registry.json`         | 可用 mock tools 的注册表，包括工具名称、输入 schema、输出 schema、TTL 和数据来源。                     |

#### `data/indexes/`

存放生成的检索索引。

| 子文件夹        | 用途                                                         |
| --------------- | ------------------------------------------------------------ |
| `vector_index/` | 面向 evidence chunks 语义检索的向量索引。                    |
| `graph_index/`  | 面向 KG 路径检索的图索引或导出的图结构。                     |

生成的索引通常不应提交到 GitHub，因为它们可以从 processed data 重新构建。

#### `data/examples/`

存放 Demo 输入和期望输出。

| 文件                                 | 用途                                                                                                    |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------- |
| `demo_inputs.json`                   | 用于测试的应急现场描述示例。                                                                           |
| `expected_outputs.json`              | 期望匹配到的规则、KG 路径、工具调用和风险标记。                                                        |
| `mall_electrical_fire_scenario.json` | 主 Demo 场景：商场电气火灾，伴随烟雾、可能有人员被困以及通道堵塞。                                      |

---

### `schemas/`

`schemas/` 文件夹定义用于数据校验的 JSON schemas。

| 文件                         | 用途                                                                                  |
| ---------------------------- | ------------------------------------------------------------------------------------- |
| `rule.schema.json`           | `stable_rules.json` 的 schema。                                                       |
| `entity.schema.json`         | `entities.json` 的 schema。                                                           |
| `relation.schema.json`       | `relations.json` 的 schema。                                                          |
| `triple.schema.json`         | `triples.json` 的 schema。                                                            |
| `evidence_chunk.schema.json` | `evidence_chunks.json` 的 schema。                                                     |
| `dynamic_state.schema.json`  | 动态状态文件的 schema，例如 sensor、route、resource 和 equipment 数据。                 |
| `tool.schema.json`           | `tool_registry.json` 的 schema。                                                       |

每个重要的 JSON 数据文件都应该有对应的 schema，以保持数据集一致、易于验证。

---

### `scripts/`

`scripts/` 文件夹包含数据处理脚本。
脚本按照数据构建流程进行编号。

| 文件                          | 用途                                                               |
| ----------------------------- | ------------------------------------------------------------------ |
| `01_extract_text.py`          | 从原始 PDF、HTML、DOCX 或其他来源文件中抽取文本。                  |
| `02_clean_chunks.py`          | 清洗并切分抽取文本，生成可用于检索的 chunks。                      |
| `03_build_stable_rules.py`    | 从法规和 SOP 中构建 4A 稳定规则。                                  |
| `04_build_kg_entities.py`     | 抽取并构建 KG 实体。                                                |
| `05_build_kg_triples.py`      | 基于已验证实体和关系构建 KG 三元组。                               |
| `06_build_evidence_chunks.py` | 构建带来源元数据的 GraphRAG evidence chunks。                       |
| `07_build_mock_tools_data.py` | 构建或更新 4C 的 mock dynamic tool data。                           |
| `08_validate_data.py`         | 根据 schemas 校验 JSON 文件，并检查跨文件一致性。                  |
| `09_build_indexes.py`         | 构建用于检索的向量索引和图索引。                                   |

---

### `src/fire_agent_demo/`

`src/` 文件夹存放可复用的系统逻辑。
与 `scripts/` 不同，这里的文件不是一次性数据处理脚本，而是 Demo 系统会使用的模块。

| 文件                 | 用途                                                                            |
| -------------------- | ------------------------------------------------------------------------------- |
| `__init__.py`        | 使 `fire_agent_demo` 成为一个 Python package。                                  |
| `rule_matcher.py`    | 根据场景关键词和结构化输入加载并匹配 4A 稳定规则。                              |
| `kg_loader.py`       | 将 KG 实体、关系和三元组加载为图结构。                                          |
| `graph_retriever.py` | 检索相关 KG 路径和 evidence chunks，用于 GraphRAG-style reasoning。             |
| `tool_runner.py`     | 调用 `tool_registry.json` 中定义的 mock tools，并返回动态状态数据。             |
| `demo_runner.py`     | 从输入场景运行最小化的 4A / 4B / 4C Demo pipeline。                             |

---

### `tests/`

`tests/` 文件夹存放单元测试和数据校验测试。

| 文件                  | 用途                                                              |
| --------------------- | ----------------------------------------------------------------- |
| `test_rules.py`       | 测试 4A 稳定规则是否能够被正确匹配。                              |
| `test_kg_schema.py`   | 测试 KG 实体、关系和三元组是否符合 schema。                       |
| `test_tools.py`       | 测试 4C mock tools 是否返回预期输出。                             |
| `test_demo_runner.py` | 测试完整的 4A / 4B / 4C Demo pipeline 是否按预期运行。            |

---

### `notebooks/`

`notebooks/` 文件夹存放探索性实验。

| 文件                        | 用途                                                     |
| --------------------------- | -------------------------------------------------------- |
| `01_data_exploration.ipynb` | 探索原始法规、SOP 和事故报告。                           |
| `02_kg_prototype.ipynb`     | 原型化 Fire KG 结构，并可视化小规模图谱。                 |
| `03_demo_query_test.ipynb`  | 在转化为稳定代码前，测试示例查询。                       |

Notebook 实验适合探索，但最终数据处理步骤应该迁移到 `scripts/` 中。

---

## 当前阶段优先级

当前阶段不以构建完整 Agent 系统或基于视频的火灾识别为目标。
优先任务是为 4A / 4B / 4C 构建干净、可调用的数据资产。

需要优先完成的最小文件集合：

```text
data/processed/4A_cag_rules/stable_rules.json
data/processed/4A_cag_rules/safety_constraints.json

data/processed/4B_fire_kg_graphrag/entities.json
data/processed/4B_fire_kg_graphrag/triples.json
data/processed/4B_fire_kg_graphrag/evidence_chunks.json

data/processed/4C_dynamic_tools/sensor_demo.json
data/processed/4C_dynamic_tools/building_layout_demo.json
data/processed/4C_dynamic_tools/resource_status_demo.json
data/processed/4C_dynamic_tools/route_status_demo.json
data/processed/4C_dynamic_tools/tool_registry.json

data/examples/mall_electrical_fire_scenario.json
scripts/08_validate_data.py
src/fire_agent_demo/demo_runner.py
```

这些文件准备好之后，项目就可以进入下一阶段：实现 Query Router、GraphRAG retrieval、FastAPI backend，以及可选的 frontend demo。
