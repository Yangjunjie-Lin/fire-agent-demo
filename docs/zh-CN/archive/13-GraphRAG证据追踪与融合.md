# GraphRAG 证据追踪与证据融合

Note: This document is kept as the dedicated GraphRAG-ready evidence traceability note. For evaluation / ablation, see [08-评估与消融说明.md](08-评估与消融说明.md).

## 阶段目标

本阶段不重新实现 GraphRAG，不引入 Neo4j，也不新增向量数据库。它是在现有 GraphRAG-ready evidence、KG triples、rule matcher、evidence retriever 和 Agent Brain 输出之上，增加 deterministic evidence trace 和 evidence bundle。

核心目标是让每个候选行动、阻断行动和缺失确认项都能看到本地知识库中绑定到它的证据来源，包括 source chunk、规则命中和 KG trace。该层只做证据追踪与解释融合，不做现场执行授权。

## 输入

主要输入包括：

- `data/processed/4B_fire_kg_graphrag/evidence_chunks.jsonl`
- `data/processed/4B_fire_kg_graphrag/triples.jsonl`
- `data/processed/4B_fire_kg_graphrag/entities.jsonl`
- `data/processed/4B_fire_kg_graphrag/relations.jsonl`
- `data/processed/4A_cag_rules/`
- Agent Brain 输出的 `candidate_actions`
- Agent Brain 输出的 `blocked_actions`
- Agent Brain 输出的 `missing_confirmations`

如果本地存在 candidate KG SQLite，证据追踪层也可以读取其中的 `evidence_chunks`、`entities`、`relations`、`triples` 及其 `kg_*` / `candidate_*` 命名变体。

## 输出

主要输出包括：

- `graph_traces`：从 KG triples / relations 生成的 deterministic trace。
- `evidence_bundles`：按 action 绑定 source chunks、matched rules 和 graph traces 后形成的证据包。
- `citation_audit`：统计 action 级 citation coverage 和 missing evidence 情况。
- `missing_evidence_summary`：列出当前本地知识库没有绑定证据的 action。
- `conflicting_evidence_summary`：列出同一 action context 下出现 support / prohibit 证据冲突的候选项。

## Evidence Bundle 字段

每个 evidence bundle 是一个 action 级解释对象，常见字段包括：

- `bundle_id`：由 action 和 claim 稳定生成的 bundle 标识。
- `action_id`：对应 Agent Brain action、blocked action 或 confirmation 的 ID。
- `action_group`：action 所属组，例如 `candidate_action`、`blocked_action` 或 `missing_confirmation`。
- `claim`：从 action title、description、reason、question 等字段拼接得到的待解释主张。
- `support_level`：证据强度，取值为 `strong`、`medium`、`weak` 或 `missing`。
- `source_chunks`：从 evidence retriever 绑定到该 action 的原始 evidence chunks。
- `matched_rules`：从 rule matcher 绑定到该 action 的规则或约束。
- `graph_traces`：从 KG triples / relations 绑定到该 action 的 GraphRAG trace。
- `evidence_status`：证据状态，取值为 `supported`、`partially_supported`、`missing` 或 `conflicting`。
- `citation_coverage`：该 action 在 source chunks、rules、graph traces 三类证据上的覆盖情况。
- `needs_human_review`：是否需要人工审核。缺失证据、冲突证据或原 action 要求人工确认时会设为 true。
- `notes`：解释安全边界、缺失证据含义和冲突证据处理方式的说明。

## 安全边界

Evidence bundle 只是辅助解释对象，不是现场执行授权。

`missing evidence` 只表示当前本地知识库没有为该 action 绑定到证据，不代表现实中不存在相关法规、SOP 或安全约束。

`conflicting evidence` 必须进入人工审核，不能自动用于执行决策。

LLM 不参与 evidence id、chunk id、rule id 或 graph trace 的生成。证据 ID、chunk ID、rule ID 和 graph trace 都来自本地结构化数据与 deterministic binding。

本阶段不更新以下 processed assets：

```text
data/processed/4A_cag_rules/
data/processed/4B_fire_kg_graphrag/
data/processed/4C_dynamic_tools/
```

## 运行命令

运行 demo：

```powershell
python scripts/demo/38_demo_graphrag_evidence_trace.py
```

也可以显式传入本地规则目录和证据目录：

```powershell
python scripts/demo/38_demo_graphrag_evidence_trace.py --rule-dir data/processed/4A_cag_rules --evidence-dir data/processed/4B_fire_kg_graphrag
```

## 测试命令

推荐使用标准库 `unittest` 运行本阶段相关测试：

```powershell
python -m unittest tests/test_evidence_trace.py
python -m unittest tests/test_evidence_bundle.py
```

如果本地安装了 `pytest`，也可以运行：

```powershell
python -m pytest tests/test_evidence_trace.py tests/test_evidence_bundle.py
```

运行完整测试集：

```powershell
python -m unittest discover -s tests -v
```

`pytest` 也可以作为可选测试入口：

```powershell
python -m pytest
```
