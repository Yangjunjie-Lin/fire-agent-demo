# 安全边界与 HITL

本项目的安全边界是方法论的一部分，不是附加说明。当前 prototype 的目标是辅助决策研究，而不是真实世界应急执行。

## 总原则

必须保持：

```text
research_demo_only=True
demo_mode=True
real_world_execution_allowed=False
allow_llm=False by default
allow_persist=False
automatic_ingestion_performed=False
processed_assets_modified=False
```

## Admin Approval 的真实含义

Admin review status 可以是：

- `approved`
- `rejected`
- `pending_approval`

但这只是 demo workflow state，不代表真实现场事实已经确认，也不授权真实世界应急执行。

推荐边界声明：

```text
This approval is for demo workflow state only. It does not confirm real-world field facts. It does not authorize emergency execution. / 该审批仅用于研究 demo 的流程状态流转，不代表真实现场事实已确认，不授权任何真实世界应急执行。
```

## Integrated HITL 与 Admin Review 的区别

Integrated HITL 关注底层 walkthrough 是否仍需要现场关键事实确认。例如：

```text
hitl_status = awaiting_human_confirmation
final_response_allowed = false
```

Admin review 关注 demo workflow 中 operator 如何标记这条记录。它不能改变底层真实现场事实，也不能把 `awaiting_human_confirmation` 解释为真实执行授权。

## LLM Boundary

LLM briefing 是可选层，默认关闭。即使未来显式启用，也必须保持：

- LLM 不生成 evidence id。
- LLM 不新增 unsupported action。
- LLM 不覆盖 Safety Checker。
- LLM 不绕过 HITL。
- LLM 不授权真实执行。
- LLM 只解释已经门控的结构化结果。

## Offline Knowledge Boundary

Offline Knowledge Flow 当前是 dry-run only。它可以预览 source categories、pipeline stages、candidate refresh plan 和 review gates，但不执行：

- crawler
- scheduler
- external network calls
- OCR / PDF / HTML parsing
- entity extraction
- relation extraction
- chunk generation
- KG rebuild
- GraphRAG-ready evidence rebuild
- data/raw write
- data/interim write
- data/processed write

## Evaluation Boundary

Evaluation + Ablation 当前是 preview only。它可以展示 metric readiness、scenario matrix axes、ablation dimensions 和 versioned summary，但不执行：

- full benchmark
- scenario matrix execution
- ablation execution
- experiment database write
- report directory database creation
- statistical comparison across runs

## Disabled by Design

以下能力在当前 research prototype 中 forbidden 或 not implemented：

- real-world emergency execution
- production dispatch
- real sensor connection
- automatic emergency action
- production graph retrieval service
- Neo4j / vector DB service
- UI server
- JWT/OAuth/RBAC

这些内容只能在未来明确的新阶段任务中单独讨论，不能通过 demo flag 或 admin approval 间接启用。
