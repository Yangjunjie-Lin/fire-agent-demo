# 数据底座说明

> 迁移提示：当前中文 canonical 文档见 [docs/zh-CN/01-系统架构.md](zh-CN/01-系统架构.md) 和 [docs/zh-CN/03-运行测试与下一步计划.md](zh-CN/03-运行测试与下一步计划.md)。旧数据底座专题已归档到 [docs/zh-CN/archive/old_phase_docs/02-数据底座.md](zh-CN/archive/old_phase_docs/02-数据底座.md)。本文保留为早期数据底座说明。

本文档说明当前 1-4 阶段的数据底座、使用方式、质量门槛和后续开发规划。数据底座的目标是把法规、SOP、案例和 mock 动态状态整理成可被 Agent 调用、可追溯、可复盘的数据资产。

## 当前边界

当前阶段只完成在线流程图中的 1-4 步：

```text
1. 现场输入 / 多源感知
2. 信息抽取与结构化
3. Query Router + Risk Assessor
4A. CAG / Prefix Cache
4B. KG + GraphRAG-ready evidence
4C. Dynamic KG + Tools mock
```

系统当前只输出结构化风险判断、证据命中和人工确认标记，不自动下达真实现场处置命令。

## 数据生命周期

```text
data/raw/
  -> OCR sidecar
  -> data/interim/extracted_text/
  -> data/interim/cleaned_chunks/
  -> data/interim/cleaned_documents/
  -> data/processed/fire_agent.db
  -> data/processed/4A_cag_rules/
  -> data/processed/4B_fire_kg_graphrag/
  -> data/processed/4C_dynamic_tools/
```

各层含义：

| 层级 | 内容 | 提交建议 |
| --- | --- | --- |
| `data/raw/` | 原始 PDF、HTML、TXT 和下载元数据 | 通常不提交 |
| `data/interim/` | OCR、原文抽取、清洗 chunk、清洗全文导出 | 通常不提交 |
| `data/processed/fire_agent.db` | 可重建 SQLite 数据库 | 不提交 |
| `data/processed/4A_cag_rules/` | 稳定规则、安全约束、SOP 模板 | 建议提交 |
| `data/processed/4B_fire_kg_graphrag/` | evidence chunks、entities、relations、triples | 建议提交 |
| `data/processed/4C_dynamic_tools/` | mock dynamic state 和 tool registry | 建议提交 |

## 数据库分层

SQLite 数据库用于数据构建和本地校验，主要包含：

- 文档证据层：`sources`、`pages`、`chunks`、`chunks_fts`。
- 4A 稳定规则层：`stable_rules`。
- 4B Fire KG 层：`entities`、`relations`、`evidence_links`。
- 4C 动态状态层：`dynamic_facts`，所有动态事实必须带 `observed_at` 和 `expires_at`。
- 多语言辅助层：`chunk_translations`、`entity_labels`。

每条 KG 关系必须通过 `evidence_links` 指向一个 `chunk_id`，再由 chunk 追溯到 `source_id` 与页码。没有证据坐标的 LLM 输出只能进入 `candidate` 状态，不能成为可执行规则。

## Processed 数据资产

### 4A CAG / Prefix Cache

```text
data/processed/4A_cag_rules/
├── stable_rules.jsonl
├── safety_constraints.jsonl
└── sop_templates.jsonl
```

用途：

- 提供稳定规则候选。
- 提供高优先级安全约束。
- 提供 SOP / ERP 中可复用的响应步骤。

当前数量：

```text
stable_rule_count: 250
safety_constraint_count: 120
sop_template_count: 100
```

### 4B Fire KG + GraphRAG

```text
data/processed/4B_fire_kg_graphrag/
├── evidence_chunks.jsonl
├── entities.jsonl
├── relations.jsonl
├── triples.jsonl
├── kg_metadata.json
└── processed_quality_report.json
```

用途：

- 提供可引用的法规、SOP 和案例 evidence chunks。
- 提供候选实体、关系和 triples。
- 支持轻量 hybrid retrieval：关键词、向量相似度、KG triple boost 和 graph expansion。

当前数量：

```text
evidence_chunk_count: 1603
entity_count: 90
relation_count: 6
triple_count: 359
```

### 4C Dynamic Tools

```text
data/processed/4C_dynamic_tools/
├── mock_dynamic_state.json
├── sensor_demo.json
├── building_layout_demo.json
├── route_status_demo.json
├── resource_status_demo.json
├── equipment_status_demo.json
└── tool_registry.json
```

用途：

- 模拟通道、传感器、装备和资源状态。
- 为 tool runner 提供本地动态状态。
- 为 Dynamic KG update 提供可追踪的 snapshot、TTL 和 stale warning。

## 构建流程

推荐命令：

```powershell
python scripts/pipeline/00_ocr_scanned_pdfs.py
python scripts/pipeline/run_data_pipeline.py
python scripts/pipeline/06_validate_clean_corpus.py
python scripts/pipeline/07_build_processed_data.py
```

拆分运行：

```powershell
python scripts/pipeline/01_extract_text.py
python scripts/pipeline/02_clean_chunks.py
python scripts/pipeline/03_build_database.py
python scripts/pipeline/04_build_candidate_kg.py
python scripts/pipeline/05_export_clean_text.py
```

兼容旧入口：

```powershell
python scripts/pipeline/run_data_pipeline.py
python scripts/pipeline/07_build_processed_data.py
```

## 质量门槛

- 原始文件按 SHA-256 去重，重复记录仍保留在 `sources` 中以维持来源审计。
- PDF 逐页抽取；文本量过低时标记 `needs_ocr`，不静默写入空知识。
- OCR sidecar 必须匹配原 PDF SHA-256 才能进入清洗层。
- 低置信度 OCR 页标记为 `review`，不能默认视为高可信证据。
- 案例 HTML 若只链接报告附件，则标记 `needs_attachment`。
- HTML 重新从原始页面抽取，不使用已经乱码的 crawler `.txt` 副本。
- 每个 chunk 保留来源、页码、语言、哈希和质量状态。
- 动态工具数据必须检查 TTL；过期数据进入 stale warning，并触发人工确认。
- 高风险、被困人员、危险源或通道阻塞场景强制人工确认。

## 后续开发规划

近期：

1. 为 4A 规则和 4B triples 增加人工 review 标注字段与审核脚本。
2. 对 `candidate` 规则、实体、关系建立 `validated` / `rejected` 工作流。
3. 为 Dynamic KG update 增加更完整的事件快照和来源追踪。
4. 把 demo 输出中的证据链整理成可审计日志格式。

中期：

1. 接入向量数据库，替换当前轻量本地向量相似度。
2. 引入真正的 GraphRAG 路径检索，支持多跳证据扩展。
3. 建立跨法规、SOP、案例的实体归一化流程。
4. 将 Safety Checker 的规则与数据底座绑定，形成可复用安全校验层。

长期：

1. 扩展更多消防法规、SOP、ERP、CERT 和事故案例来源。
2. 支持真实传感器、BIM、GIS 或调度系统接口，但必须保留人工确认边界。
3. 形成“现场反馈 -> 新案例 -> 图谱更新 -> 人工审核”的闭环。

