# 消防应急智能体 Demo

本项目是一个面向消防应急场景的 **KG + GraphRAG + Agent** 原型系统。当前开发重点是把现场文本输入结构化，并调用 4A 稳定规则、4B Fire KG / GraphRAG 证据和 4C 动态工具 mock 数据，输出可追溯、可审计、需要人工确认的结构化结果。

当前仓库定位是 **消防应急 Agent 的数据底座与最小可运行 demo**，不是生产级消防指挥系统，也不会自动下达真实现场处置命令。

## 当前进度

当前项目已经完成从消防现场文本输入到安全辅助响应输出的 demo 级闭环，并额外加入了端到端认证加密、审计链和 demo key 管理。

已完成模块包括：

```text
1. 现场输入 / 多源感知
2. 信息抽取与结构化
3. Query Router + Risk Assessor
4A. CAG / Prefix Cache 稳定规则
4B. Fire KG + GraphRAG-ready 证据数据
4C. Dynamic KG + Tools mock 数据
5. Agent Brain
6. Response Composer
7. Safety Checker
8. Human-in-the-loop
9. Final Response Composer
10. Crypto Auth v1.1
11. Audit Layer v1
12. Secure Full Pipeline Orchestrator
13. Key Management v1
```

当前可运行能力包括：

- 解析消防现场文本，抽取建筑、楼层、区域、火情、烟雾、人员和通道状态。
- 根据风险信号执行 Query Router 与 Risk Assessor。
- 匹配 4A 稳定规则、安全约束和 SOP 模板。
- 检索 4B evidence chunks，并使用候选 KG triples 做轻量 GraphRAG 扩展。
- 调用 4C mock tools 查询通道、传感器、装备和资源状态。
- 由 Agent Brain 生成候选行动、禁止行动和待人工确认项。
- 通过 Safety Checker 检查候选行动是否违反安全边界。
- 通过 Human-in-the-loop 控制最终响应是否允许生成。
- 通过 Final Response Composer 输出最终辅助响应。
- 通过 Crypto Auth v1.1 对请求和响应进行签名、验签、加密和解密。
- 通过 Audit Layer v1 记录 hash-chain 审计日志。
- 通过 Key Management v1 使用 `.demo_keys/` 管理 demo key pair 和 public key registry。

## 技术栈

当前项目采用轻量、本地优先、可复现的技术栈，尽量避免在 demo 阶段过早引入重型外部服务。

| 模块 | 当前使用技术 | 用途 |
| --- | --- | --- |
| 主要语言 | Python 3.12 或接近版本 | 数据处理、规则匹配、检索、mock 工具调用和测试 |
| 数据采集 | Scrapy、itemadapter | 消防法规、政策、SOP、案例页面采集 |
| HTML 解析 | beautifulsoup4、lxml、Python `html.parser` fallback | 网页正文抽取、链接和附件识别 |
| PDF 文本抽取 | pypdf | PDF 页级文本抽取、页码保留和来源追踪 |
| OCR | rapidocr-onnxruntime、Poppler `pdftoppm` | 扫描 PDF 转图片并执行本地 OCR |
| 数据存储 | JSON、JSONL、SQLite | processed 数据资产、构建中间产物和本地数据库 |
| SQLite 检索 | SQLite FTS5 | 本地全文检索能力预留 |
| Schema 约束 | JSON Schema 文件 | incident、entity、relation、evidence chunk 等结构约束 |
| 规则系统 | 自定义 deterministic rule matcher | 4A 稳定规则、安全约束和 SOP 模板匹配 |
| 证据检索 | 关键词匹配、中文 n-gram / 英文 token 轻量向量、余弦相似度 | 当前本地 hybrid evidence retrieval |
| 图谱增强 | JSONL triples、entity-chunk index、graph path expansion | 4B Fire KG / GraphRAG-ready 证据扩展 |
| 动态工具 | 本地 JSON mock state、TTL stale check | 4C 通道、传感器、装备、资源状态模拟 |
| Agent 编排 | Query Router、Risk Assessor、behavior demo shell | 现场输入到规则、证据、工具调用的确定性流程 |
| 测试 | Python 标准库 `unittest` | 单元测试和集成测试 |
| 项目组织 | `src/` package layout、兼容 wrapper、分组 scripts | 保持源码分层和旧命令兼容 |

当前尚未接入但已在规划中的技术：

- LLM API：用于候选方案生成、证据总结和更复杂的推理，但必须受 Safety Checker 和人工确认约束。
- 向量数据库：用于替换当前轻量本地向量检索。
- Neo4j / NetworkX：用于更完整的 Fire KG 路径检索和图分析。
- 前端框架：用于展示现场输入、证据链、工具调用和人工确认流程。
- 真实外部系统接口：如传感器、BIM、GIS、调度系统，目前均以 mock 数据替代。

## 项目结构

整理后的目录按“数据资产、源码分层、脚本分组、文档说明”组织。

```text
fire-agent-demo/
├── README.md
├── requirements.txt
├── app.py
├── docs/
│   ├── 00_project_structure.md
│   ├── 05_data_foundation.md
│   ├── 06_multilingual_strategy.md
│   └── 07_secure_pipeline.md
├── data/
│   └── processed/
│       ├── 4A_cag_rules/
│       ├── 4B_fire_kg_graphrag/
│       └── 4C_dynamic_tools/
├── schemas/
├── scrapers/
├── scripts/
│   ├── pipeline/
│   ├── demo/
│   └── *.py
├── src/
│   └── fire_agent_demo/
│       ├── input/
│       ├── agent/
│       ├── knowledge/
│       ├── tools/
│       ├── security/
│       ├── foundation/
│       └── *.py
└── tests/
```

源码分层说明：

| 目录 | 职责 |
| --- | --- |
| `src/fire_agent_demo/input/` | 现场文本解析与 incident 结构化 |
| `src/fire_agent_demo/agent/` | Query Router、风险评估与 demo 编排 |
| `src/fire_agent_demo/knowledge/` | 4A 规则匹配、4B 证据检索和 KG/GraphRAG 扩展 |
| `src/fire_agent_demo/tools/` | 4C mock 工具调用、动态 KG 更新和 TTL 检查 |
| `src/fire_agent_demo/security/` | Crypto Auth、Audit Layer、Key Management 和安全 pipeline 支撑模块 |
| `src/fire_agent_demo/foundation/` | 原始数据抽取、清洗、OCR、数据库和候选 KG 构建 |
| `src/fire_agent_demo/*.py` | 兼容旧 import 的薄 wrapper，新代码建议使用分层目录 |

脚本分组说明：

| 目录 | 职责 |
| --- | --- |
| `scripts/pipeline/` | 数据抽取、清洗、数据库、候选 KG 和 processed 资产构建 |
| `scripts/demo/` | 行为 demo、规则匹配 demo、证据检索 demo、工具调用 demo |
| `scripts/*.py` | 兼容旧命令的入口，例如 `python scripts/10_demo_behavior.py` |

更详细说明见 [docs/00_project_structure.md](docs/00_project_structure.md)。

## 安装依赖

建议使用 Python 3.12 或接近版本。

```powershell
python -m pip install -r requirements.txt
```

依赖说明见上方“技术栈”。其中 OCR 页图像转换依赖系统工具 Poppler 的 `pdftoppm`，需要提前安装并加入 `PATH`。

## Secure Full Pipeline Demo

### 主展示入口

推荐使用一键展示命令：

```powershell
python scripts/showcase_secure_pipeline.py
```

这会使用 `.demo_keys/` 中的持久化 demo keys，并模拟全部人工确认通过。

### 主安全演示

也可以直接运行完整安全消防应急 Agent pipeline：

```powershell
python scripts/23_demo_secure_full_pipeline.py --approve-all --use-demo-keys --init-demo-keys
```

这条命令会串起：

1. Key Management v1
2. Crypto Auth v1.1
3. Agent pipeline
4. Safety Checker
5. Human-in-the-loop
6. Final Response Composer
7. Audit Layer v1

期望输出中应包含：

```text
request_valid: True
response_valid: True
audit_valid: True
final_status: final_assistive_response_ready
real_world_execution_allowed: False
```

`real_world_execution_allowed: False` 表示该项目只生成辅助决策响应，不授权真实世界应急执行。

### Demo 模式

```powershell
python scripts/23_demo_secure_full_pipeline.py
```

不模拟人工审批，期望输出：

```text
hitl_status: awaiting_human_confirmation
final_response_allowed: False
```

```powershell
python scripts/23_demo_secure_full_pipeline.py --approve-all
```

使用内存 demo keys，并模拟人工确认通过。

```powershell
python scripts/23_demo_secure_full_pipeline.py --approve-all --use-demo-keys
```

使用 `.demo_keys/` 中已存在的持久化 demo keys。

```powershell
python scripts/23_demo_secure_full_pipeline.py --approve-all --reject CONFIRM_POWER_ISOLATION
```

模拟某个人工确认项被拒绝，期望输出：

```text
hitl_status: rejected_or_needs_revision
final_status: blocked_by_human_review
final_response_allowed: False
```

### 密钥与日志安全提示

`.demo_keys/` 包含私钥，不能提交到 Git。

`data/processed/audit/*.jsonl` 是运行时生成的审计日志，也不应提交。

更详细的安全链路说明见 [docs/07_secure_pipeline.md](docs/07_secure_pipeline.md)。

## 运行 Demo

推荐使用新的分组脚本路径：

```powershell
python scripts/demo/10_demo_behavior.py "商场三层起火，有人员被困且出口堵塞，请查询处置流程和当前通道"
```

兼容旧入口仍可使用：

```powershell
python scripts/10_demo_behavior.py "商场三层起火，有人员被困且出口堵塞，请查询处置流程和当前通道"
```

示例输入：

```text
购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，东侧疏散通道被杂物堵塞。
```

输出中应包含：

- 结构化 incident 信息。
- Query Router 决策与风险等级。
- 命中的 4A 规则、安全约束和 SOP。
- 相关 4B evidence chunks、KG triples 和 graph paths。
- 4C mock tools 的调用结果。
- 动态风险信号、过期数据提醒和人工确认标记。

其他 demo：

```powershell
python scripts/demo/11_demo_rule_matcher.py
python scripts/demo/12_demo_evidence_retriever.py
python scripts/demo/13_demo_tool_runner.py
```

## 重新构建数据资产

如需从 `data/raw/` 重新构建数据底座，推荐按以下顺序运行：

```powershell
python scripts/pipeline/00_ocr_scanned_pdfs.py
python scripts/pipeline/run_data_pipeline.py
python scripts/pipeline/06_validate_clean_corpus.py
python scripts/pipeline/07_build_processed_data.py
```

兼容旧入口也可继续使用：

```powershell
python scripts/00_ocr_scanned_pdfs.py
python scripts/run_data_pipeline.py
python scripts/06_validate_clean_corpus.py
python scripts/07_build_processed_data.py
```

完整 pipeline 拆分如下：

```text
00_ocr_scanned_pdfs.py      扫描 PDF OCR sidecar 生成
01_extract_text.py          PDF / HTML 原文抽取
02_clean_chunks.py          文档清洗与证据 chunk 切分
03_build_database.py        SQLite 数据库构建
04_build_candidate_kg.py    starter KG 候选图谱构建
05_export_clean_text.py     清洗全文导出
06_validate_clean_corpus.py 清洗语料完整性校验
07_build_processed_data.py  生成 4A / 4B / 4C processed 资产
```

## 数据资产说明

当前 demo 直接依赖以下 processed 数据：

```text
data/processed/4A_cag_rules/
├── stable_rules.jsonl
├── safety_constraints.jsonl
└── sop_templates.jsonl

data/processed/4B_fire_kg_graphrag/
├── evidence_chunks.jsonl
├── entities.jsonl
├── relations.jsonl
├── triples.jsonl
├── kg_metadata.json
└── processed_quality_report.json

data/processed/4C_dynamic_tools/
├── mock_dynamic_state.json
├── sensor_demo.json
├── building_layout_demo.json
├── route_status_demo.json
├── resource_status_demo.json
├── equipment_status_demo.json
└── tool_registry.json
```

当前 processed 数据统计：

```text
evidence_chunk_count: 1603
stable_rule_count: 250
safety_constraint_count: 120
sop_template_count: 100
entity_count: 90
relation_count: 6
triple_count: 359
```

`data/raw/`、`data/interim/`、`data/indexes/`、`data/processed/fire_agent.db` 属于原始数据或可重建产物，通常不提交到 Git。

## 运行测试

```powershell
python -m unittest discover -s tests -v
```

当前测试覆盖：

- 现场输入解析。
- Query Router 与风险门控。
- 4A rule matcher。
- 4B evidence retriever。
- 4C tool runner 与 Dynamic KG update。
- 数据底座抽取、清洗、数据库导入。

## 开发约定

- 新业务代码优先放入分层目录，不再继续把实现堆到 `src/fire_agent_demo/` 根目录。
- 根目录 wrapper 用于兼容旧 import，不建议在新代码中继续扩展。
- 新脚本优先放入 `scripts/pipeline/` 或 `scripts/demo/`，根目录脚本只保留兼容入口。
- 高风险输出必须保留证据来源、风险原因和人工确认标记。
- 机器翻译可以辅助召回和展示，但不能替代原文证据。
- 4A/4B/4C processed 数据是当前阶段的功能契约，移动或改名前需要同步修改默认路径和测试。

## 后续开发规划

近期计划：

1. 完善第 5 步 Agent Brain：任务拆解、证据融合、来源追踪、置信度和冲突处理。
2. 增加第 6 步候选方案生成：把规则、证据和动态工具结果组织为可解释建议。
3. 增加第 7 步 Safety Checker：校验禁忌操作、资源约束、时间约束和 KG 一致性。
4. 增加第 8 步 Human-in-the-loop：对高风险疏散、调度、进入、灭火方式等强制人工确认。
5. 增加第 9 步输出与执行层：生成面向指挥员的结构化输出、证据链和不确定性说明。
6. 增加第 10 步反馈更新层：把执行反馈沉淀为新案例，并触发 Dynamic KG 更新。

中期计划：

1. 接入真正的向量索引和 GraphRAG 路径检索。
2. 完善 Fire KG schema、实体归一化和关系抽取流程。
3. 建立人工 review 标注流程，将候选规则和候选 KG 从 `candidate` 推进到 `validated`。
4. 构建前端 demo，用于展示输入、路由、证据、工具调用和人工确认链路。
5. 加强中文输入到英文 evidence 的 query expansion 与术语表管理。

长期计划：

1. 接入 Neo4j / NetworkX / vector database 等图谱与检索基础设施。
2. 支持更多地区消防法规、SOP、ERP、CERT 和事故案例。
3. 形成可复盘的审计日志与案例沉淀流程。
4. 探索 CAG / Prefix KV cache 在稳定规则调用中的作用。
5. 在安全边界清晰的前提下，评估与真实传感器、BIM、GIS 或调度系统的接口方式。
