# 中英双语数据策略

> 迁移提示：新的文档入口见 [docs/README.md](README.md) 和 [docs/zh-CN/README.md](zh-CN/README.md)。旧双语数据策略相关内容已归档到 [docs/zh-CN/archive/old_phase_docs/02-数据底座.md](zh-CN/archive/old_phase_docs/02-数据底座.md)。本文保留为专题说明。

本项目的数据来源包含中文法规、中文政策、英文消防规范、英文 SOP / ERP / CERT 文档和中英文混合案例材料。双语策略的目标是提高召回与展示体验，同时保证高风险输出仍能追溯到原始证据。

## 基本结论

首版不建立相互独立的“中文库”和“英文库”。项目使用一个统一的证据数据库和一套 Fire KG，原文按 chunk 保存语言标签；机器翻译作为原文的派生记录单独存放，不能覆盖原始证据。

拆成两个数据库会带来三类问题：

- 同一法规、SOP 或案例需要双份更新。
- 中英文实体和关系容易漂移。
- 回答引用时难以确认来自官方原文还是机器翻译。

只有在权限、司法辖区或部署区域必须物理隔离时，才考虑分库。

## 翻译所在层级

推荐流程：

```text
原始 PDF / HTML
  -> 原文抽取 / OCR
  -> 原文清洗与证据分块
  -> 每个 chunk 标记 zh / en / mixed / unknown
  -> 原文 Fire KG 与 evidence links
  -> 多语检索、查询扩展、可选 chunk 翻译缓存
  -> 按用户语言组织回答，并引用原文页码
```

翻译应发生在“证据分块之后、检索或展示附近”，不应先把所有英文资料翻成中文再抽取实体关系。知识事实必须从原文建立；翻译只帮助召回和阅读。

## 数据模型

| 表或字段 | 用途 |
| --- | --- |
| `chunks.language` | 按片段记录 `zh`、`en`、`mixed` 或 `unknown` |
| `chunk_translations` | 保存 chunk 级机器翻译、模型版本、术语版本和审核状态 |
| `entities` | 保存语言无关的稳定实体 ID |
| `entity_labels` | 保存实体多语言名称、别名和 preferred label |
| `evidence_links` | 始终指向原文 chunk 和页码 |

关键原则：

- 机器翻译是缓存，不是新证据。
- 机器翻译不能成为高风险建议的唯一依据。
- 官方双语版本应作为两个原始来源保存，并通过 `TRANSLATION_OF` 或 `SAME_AS` 关联。
- 术语表需要版本控制，避免不同阶段翻译漂移。

## 推荐检索流程

1. 对用户问题做语言检测，并完成现场信息结构化。
2. 使用多语 embedding 或轻量 query expansion 在统一证据库中检索原文 chunks。
3. 召回不足时，对查询做中英双向扩展，不默认翻译整个语料库。
4. GraphRAG 使用语言无关实体 ID 扩展路径，再按用户语言选择 `entity_labels`。
5. 回答可以翻译，但引用展示原文标题、页码和 evidence ID。
6. 高风险输出必须回到原始语言证据进行 Safety Checker 和人工确认。

## 消防领域术语约束

建议维护受版本控制的术语表，例如：

| 中文 | 英文 |
| --- | --- |
| 安全出口 | emergency exit |
| 疏散通道 | evacuation route |
| 消防车通道 | fire engine accessway / fire lane |
| 防火分区 | fire compartment |
| 排烟系统 | smoke exhaust system |
| 自动喷水灭火系统 | automatic sprinkler system |
| 人员被困 | trapped occupants |
| 初起火灾 | incipient fire |

法规中的 `shall`、`should`、`may`、`must`、`不得`、`应`、`宜` 不能自由改写。这些词直接影响规则强度、风险等级和 Safety Checker 判断。

## 当前使用方式

当前 demo 已经在 chunk 层保留语言字段，并通过关键词、结构化风险信号和轻量中文/英文术语匹配完成初步召回。运行方式：

```powershell
python scripts/demo/12_demo_evidence_retriever.py
python scripts/demo/10_demo_behavior.py "商场三层起火，有人员被困且出口堵塞，请查询处置流程和当前通道"
```

后续如果引入翻译缓存，应优先补充：

```text
data/processed/translation_cache/
schemas/chunk_translation.schema.json
schemas/entity_label.schema.json（如需要）
```

## 后续开发规划

近期：

1. 建立消防领域中英术语表，并在 rule matcher 与 evidence retriever 中复用。
2. 为 `entity_labels` 增加首批人工校对的中文/英文 label。
3. 对中文 query 到英文 evidence 的召回效果做测试集。

中期：

1. 接入多语 embedding，减少手工关键词扩展成本。
2. 增加 chunk 翻译缓存，但保留原文 evidence ID 和页码。
3. 为官方双语来源增加 `SAME_AS` / `TRANSLATION_OF` 关系。

长期：

1. 支持按用户语言输出完整报告，同时保留原文证据链。
2. 对高风险建议建立双语 Safety Checker 术语一致性校验。
3. 将人工审核过的术语、实体 label 和翻译缓存纳入版本管理。

