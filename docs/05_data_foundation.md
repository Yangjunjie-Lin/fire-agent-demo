# 1-4 步数据底座与行为框架

## 当前边界

本阶段只完成在线流程图中的 1-4 步：现场文本输入、信息结构化、查询路由与风险评估、以及 4A/4B/4C 可调用的数据底座。系统只生成知识路由与风险门控结果，不自动下达现场处置命令。

## 数据生命周期

```text
data/raw (不可修改)
  -> OCR sidecar（仅扫描件，带 PDF 哈希、页码和置信度）
  -> documents.jsonl + pages.jsonl (原文、页码、哈希、抽取状态)
  -> cleaned_documents/*.txt（去重后的完整清洗文本，保留页码边界）
  -> chunks.jsonl (清洗后的证据片段)
  -> fire_agent.db (全文检索 + Fire KG + 稳定规则 + 动态事实)
```

每条 KG 关系必须通过 `evidence_links` 指向一个 `chunk_id`，片段再指向 `source_id` 与页码。没有证据坐标的 LLM 输出只能进入 `candidate` 状态，不能成为可执行规则。候选图谱重建只替换 `starter_kg_v1` 自己生成的记录，不删除人工校验或外部导入的图谱数据。

## 数据库分层

- 文档证据层：`sources`、`pages`、`chunks`、`chunks_fts`
- 4A 稳定规则层：`stable_rules`
- 4B Fire KG 层：`entities`、`relations`、`evidence_links`
- 4C 动态状态层：`dynamic_facts`，所有事实必须带 `observed_at` 和 `expires_at`

建议首版实体类型使用：事件、地点、火、烟、人员、资源、危险源、通道、行动、装备、规则、案例和组织。关系类型先保持小而稳定，见 `schemas/relation.schema.json`。

## 运行

```powershell
python -m pip install -r requirements.txt
python scripts/00_ocr_scanned_pdfs.py
python scripts/run_data_pipeline.py
python scripts/10_demo_behavior.py "商场三层起火，有人员被困且出口堵塞，请查询处置流程和当前通道"
```

也可以依次运行 `01_extract_text.py`、`02_clean_chunks.py`、`03_build_database.py`、`04_build_candidate_kg.py`、`05_export_clean_text.py`、`06_validate_clean_corpus.py`，便于定位某一阶段的问题。

## 质量门槛

- 原始文件按 SHA-256 去重，但重复记录仍保留在 `sources` 中以维持来源审计。
- PDF 逐页抽取；文本量过低时标记 `needs_ocr`，不静默写入空知识。
- OCR 使用本地 RapidOCR，sidecar 必须匹配原 PDF SHA-256 才能进入清洗层；低于阈值的页标记为 `review`。
- 案例 HTML 若只链接报告附件，则标记 `needs_attachment`，网页导航和元数据不进入证据 chunks。
- 附件已下载后，HTML 外壳标记为 `metadata_only`；报告 PDF 才作为案例正文入库。
- HTML 重新从原始页面抽取，不使用已经乱码的 crawler `.txt` 副本。
- 每个 chunk 保留来源、页码、语言、哈希和质量状态。
- 高风险、被困人员、危险源或通道阻塞场景强制人工确认。

## 下一阶段

先对 `needs_ocr` 文件做中文 OCR，再从 chunk 中抽取实体/关系候选。候选需经过 Schema 校验、实体归一化和证据核验，之后才能把 `status` 从 `candidate` 改为 `validated`。动态传感器数据不要与法规事实混表，过期数据应按 TTL 从决策上下文中剔除。
