# 脚本说明

脚本目录按用途分为两类：

- `pipeline/`：数据抽取、清洗、数据库构建、候选 KG 构建和 processed 资产生成。
- `demo/`：可直接运行的行为 demo、规则匹配 demo、证据检索 demo 和动态工具 demo。

根目录下的编号脚本是兼容入口，所以已有命令仍然可用，例如：

```powershell
python scripts/10_demo_behavior.py
python scripts/run_data_pipeline.py
```

新开发和文档示例建议使用分组后的规范路径：

```powershell
python scripts/demo/10_demo_behavior.py
python scripts/pipeline/run_data_pipeline.py
```

## Pipeline 脚本

```text
00_ocr_scanned_pdfs.py      扫描 PDF OCR sidecar 生成
01_extract_text.py          PDF / HTML 原文抽取
02_clean_chunks.py          文档清洗与证据 chunk 切分
03_build_database.py        SQLite 数据库构建
04_build_candidate_kg.py    starter KG 候选图谱构建
05_export_clean_text.py     清洗全文导出
06_validate_clean_corpus.py 清洗语料完整性校验
07_build_processed_data.py  生成 4A / 4B / 4C processed 资产
run_data_pipeline.py        串联 01-05 的常用构建流程
```

## Demo 脚本

```text
10_demo_behavior.py            完整 demo：解析、路由、规则、证据、工具调用
11_demo_rule_matcher.py        单独测试 4A 规则匹配
12_demo_evidence_retriever.py  单独测试 4B 证据检索
13_demo_tool_runner.py         单独测试 4C mock tools
```

后续新增脚本时，数据构建类放入 `pipeline/`，交互演示类放入 `demo/`，根目录只在需要兼容旧命令时增加薄入口。

