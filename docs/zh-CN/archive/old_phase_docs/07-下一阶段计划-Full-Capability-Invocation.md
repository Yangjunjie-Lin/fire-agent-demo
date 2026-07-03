# 下一阶段计划：Full Capability Invocation

## 下一阶段目标

下一阶段定义为：

```text
Full Capability Invocation and Systematic End-to-End Integration
```

推荐下一阶段：

```text
Phase 7: Capability Invocation Matrix v1
```

推荐分支：

```text
feature/capability-invocation-matrix-v1
```

目标不是立即开启所有真实功能，而是系统性调用每一个 safe、read-only、preview-only 或 dry-run capability，并验证 disabled-by-design / forbidden capability 仍保持 non-executable。

## 为什么不是直接开启所有功能

当前项目是消防应急辅助决策 research prototype，不是生产级应急指挥系统。直接开启 crawler、scheduler、offline ingestion、processed asset write、benchmark execution、real sensor connection 或 real-world execution 会破坏 safe-by-default 边界。

下一阶段要做的是 systematic invocation，而不是 unsafe activation。

## Capability Invocation Matrix

Phase 7 应记录每个 capability：

- invocation status
- mode
- result envelope
- safety flags
- read/write behavior
- deferred reason
- whether it is ready for deeper module upgrade

建议字段：

| Field | Meaning |
| --- | --- |
| capability_id | 能力 ID |
| integration_status | connected / preview_only / disabled_by_design 等 |
| invocation_mode | run / read_only / preview / dry_run / off / forbidden |
| current_entrypoint | 当前调用入口 |
| executed_in_test | 是否在测试中调用 |
| writes_runtime | 是否写 runtime JSONL |
| writes_processed_assets | 是否写 processed assets |
| allow_llm | 是否允许 LLM |
| allow_persist | 是否允许持久化到知识资产 |
| safety_boundary | 安全边界说明 |
| deferred_scope | 后续未启用内容 |

## 分阶段启用顺序

建议过程：

1. Phase 7: Capability Invocation Matrix
2. Phase 8: Full Safe-mode End-to-End Invocation
3. Phase 9: Selective Module Upgrade
4. Phase 10: Controlled Offline Knowledge Refresh, still dry-run-first

每一步都必须先保持 read-only / preview-only / dry-run 证据，再讨论是否允许更高风险写入。

## Phase 7 验收标准

- Matrix 包含所有 admin capability。
- 每个 capability 有 status、mode、risk、read/write boundary。
- read-only / preview-only / dry-run capability 不改 raw / interim / processed assets。
- disabled_by_design / forbidden capability 必须保持 non-executable，不能被调用成 execution。
- full-system walkthrough 仍保持 bounded summary。
- non-interactive admin CLI 仍兼容。

## 安全边界

下一阶段仍然必须保持：

- `research_demo_only=True`
- `real_world_execution_allowed=False`
- `allow_llm=False` by default
- `allow_persist=False`
- `automatic_ingestion_performed=False`
- `processed_assets_modified=False`
- no production dispatch
- no real sensor connection
- no real-world action authorization

禁止把任何 demo approval 描述成真实现场事实确认或真实执行授权。

## 建议测试命令

```powershell
python -m compileall src scripts tests
python -m unittest tests/test_admin_control_panel_v2.py -v
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

## Deferred Scope

仍然 deferred：

- real_world_emergency_execution
- production_dispatch
- real_sensor_connection
- llm_decision_authority
- offline_ingestion_execution
- crawler_or_scheduler_execution
- source registry database
- ingestion database
- processed asset write pipeline
- kg_or_graphrag_rebuild
- full_benchmark_execution
- scenario_matrix_execution
- ablation_execution
- experiment_database_write
- report_directory_database_creation
- ui_server
- JWT/OAuth/RBAC
