# Prototype Admin Control Panel v2 / 原型总控制台设计

本文档说明 **Prototype Admin Control Panel v2** 的设计目标、v2.0 实现边界和后续 v2.1 / v2.2 扩展方向。

当前版本定位为：

```text
Prototype Admin Control Panel v2.0
= PrototypeAdminApp admin facade
= 登录 / 事件输入 / integrated walkthrough / HITL 状态流转 / runtime 记录 / 审计追踪
= read-only Data Browser / offline dry-run / evaluation preview / capability map
= evaluation_ablation versioned reporting component / full-system walkthrough
≠ 生产后台
≠ 真实应急指挥系统
≠ 自动离线知识入库系统
```

当前里程碑：

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

它完成的是 safe-by-default 的 admin-facing integration loop，而不是所有模块的真实完整启用。

---

## 1. 为什么需要 Admin Control Panel v2

Integrated Prototype Walkthrough v1 已经可以通过：

```powershell
python scripts/showcase_prototype.py --run integrated
```

跑通一条端到端研究原型链路：

```text
Scenario input
-> Structured incident
-> Rule matching
-> Evidence retrieval
-> Dynamic state query
-> Risk / confidence
-> Agent Brain
-> Evidence bundle / citation audit
-> Safety Checker
-> HITL
-> Deterministic final response
-> Optional constrained LLM briefing
-> Final display / fallback
```

Admin Control Panel v2.0 的作用不是再新增一个算法 demo，而是把 integrated walkthrough 包装成一个更像系统入口的在线事件生命周期：

```text
登录操作员
-> 输入事件
-> 系统分析
-> 人工审批 / 拒绝 / 保存 pending
-> 保存最小事件记录
-> 查看事件上下文
-> 写入审计日志
```

这样汇报时可以从：

```text
我有一个 integrated demo 可以跑通
```

升级为：

```text
我有一个研究原型总控制台，可以管理在线事件的最小生命周期，并保留安全边界和审计追踪。
```

---

## 2. v2.0 实际菜单

v2.0 采用收敛后的最小闭环菜单：

```text
Prototype Admin Control Panel v2.0

Current operator: <operator_name>
Session: authenticated
Demo mode: true
Real-world execution: false

0. Full System Walkthrough / Full demo overview

1. Online Incident Flow / 在线事件流程
   1.1 New incident input / 新事件输入
   1.2 Run integrated incident walkthrough / 运行集成事件流程
   1.3 Review HITL gate / 人工审核门控
   1.4 Save incident record / 保存事件记录
   1.5 Incident context browser / 事件上下文读取

2. Offline Knowledge Flow / 离线知识流程
   2.1 Static knowledge refresh dry-run / 静态知识刷新 dry-run
   2.2 Data asset summary / 数据资产只读摘要

3. Version + Evaluation / 版本控制与评估
   3.1 View version details / 查看版本详情
   3.2 Scenario matrix preview / 场景矩阵预览
   3.3 Ablation experiment preview / 消融实验预览
   3.4 View capability map / 查看能力地图

4. Audit Log / 审计日志
   4.1 View current session audit log / 查看当前 session 审计日志
   4.2 View incident operation logs / 查看事件操作日志

5. Exit
```

其中 v2.0 当前已实现的 safe integration loop 是：

```text
Login / session
-> New incident input
-> Run integrated walkthrough
-> Review HITL gate
-> Data Browser read-only summary
-> Offline Knowledge dry-run
-> Evaluation preview
-> evaluation_ablation versioned reporting component
-> Full System Walkthrough
-> Audit log
```

Offline Knowledge Flow 和 Version + Evaluation 在当前 v2.0 中仍然是 dry-run / preview-only，不启动真实爬虫、真实入库、真实调度器、benchmark/ablation execution 或实验数据库。

---

## 3. 推荐运行命令

直接运行交互式 admin shell：

```powershell
python scripts/admin/01_admin_control_panel_v2.py
```

非交互式运行一次在线事件生命周期：

```powershell
python scripts/admin/01_admin_control_panel_v2.py `
  --non-interactive `
  --operator Junjie `
  --admin-password demo-admin `
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" `
  --review pending
```

只查看 v2.0 实现范围和延期范围：

```powershell
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

推荐的阶段性汇报入口：

```powershell
python scripts/admin/01_admin_control_panel_v2.py `
  --non-interactive `
  --full-system-walkthrough `
  --operator Junjie `
  --admin-password demo-admin `
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" `
  --review pending `
  --no-runtime-write
```

`--full-system-walkthrough` 会返回标准 result envelope 和 bounded full-system summary。它复用已有 app methods，不复制核心模块逻辑，也不修改 processed assets。

预览一次生命周期但不写 runtime JSONL：

```powershell
python scripts/admin/01_admin_control_panel_v2.py `
  --non-interactive `
  --operator Junjie `
  --admin-password demo-admin `
  --scenario "shopping mall electrical room fire" `
  --review save_pending `
  --no-runtime-write
```

---

## 4. Runtime 记录位置

v2.0 只写运行时管理记录，不写离线知识资产。

```text
data/runtime/admin_incidents.jsonl
data/runtime/admin_audit_log.jsonl
```

这两个文件属于 runtime 管理记录，不属于 `data/processed/` 的知识资产。

### 4.1 Incident record schema

最小事件记录包含：

```text
incident_id
operator_name
created_at
scenario_text
status
risk_level
hitl_status
final_status
final_response_allowed
evidence_bundle_count
real_world_execution_allowed
research_demo_only
demo_mode
allow_llm
allow_persist
automatic_ingestion_performed
processed_assets_modified
approval_boundary
run_summary
context_snapshot
```

### 4.2 Audit record schema

审计记录包含：

```text
audit_id
timestamp
operator_name
session_id
action
target_type
target_id
result
demo_mode
real_world_execution_allowed
details
```

---

## 5. HITL 审批边界

v2.0 的人工审批只用于 demo workflow 状态流转。

必须保留以下边界说明：

```text
This approval is for demo workflow state only.
It does not confirm real-world field facts.
It does not authorize emergency execution.

该审批仅用于研究 demo 的流程状态流转，
不代表真实现场事实已确认，
不授权任何真实世界应急执行。
```

因此，即使 operator 在 demo 中选择 `approved`，也只代表：

```text
admin incident record status = approved
```

不代表：

```text
现场事实已确认
真实应急行动已授权
系统可以直接执行现实世界操作
```

---

## 6. v2.0 安全边界

每次 v2.0 输出都应保留：

```text
research_demo_only = true
demo_mode = true
real_world_execution_allowed = false
allow_llm = false
allow_persist = false
automatic_ingestion_performed = false
processed_assets_modified = false
```

解释：

- `allow_llm = false`：Admin v2.0 默认不启用 LLM briefing。
- `allow_persist = false`：不允许把在线事件自动写入离线知识资产或 `data/processed/`。
- runtime JSONL 只用于 admin 运行时记录，不是知识库入库。
- 不连接真实传感器。
- 不启动 Neo4j / vector DB。
- 不启动 UI server。
- 不做真实 emergency execution。

---

## 7. v2 full design 蓝图

完整 v2 蓝图保留如下，但不在 v2.0 一次性实现：

```text
Prototype Admin Control Panel v2

0. Login / 身份认证
   - Demo operator login
   - Session status

1. Online Incident Flow / 在线事件流程
   1.1 New incident input / 新事件输入
   1.2 Run integrated incident walkthrough / 运行集成事件流程
   1.3 Incident directory / 事件目录
       - Pending approval
       - Approved
       - Rejected
       - Processing
       - Processed
   1.4 Incident context browser / 事件上下文读取
       - Structured incident
       - Rule matches
       - Evidence retrieval
       - Dynamic state
       - Risk / confidence
       - Agent Brain result
       - Evidence bundle / citation audit
       - Safety / HITL
       - Final display / fallback

2. Offline Knowledge Flow / 离线知识流程
   2.1 Static knowledge refresh dry-run / 静态知识刷新 dry-run
   2.2 Source site registry / 目标网站目录和 URL
   2.3 Crawl schedule config preview / 定期爬取设置预览
   2.4 Offline data directory / 离线数据目录
       - Pending review
       - Approved
       - Rejected
       - Processing
       - Processed
   2.5 Offline data browser / 离线数据读取
       - Raw sources
       - Cleaned chunks
       - Rules / CAG assets
       - GraphRAG-ready evidence
       - Dynamic state logs
       - Data operation logs
   2.6 Scenario-derived case candidate / 场景实例候选更新

3. Version + Evaluation / 版本控制与评估
   3.1 View version details / 查看版本详情
   3.2 Scenario matrix preview / 场景矩阵预览
   3.3 Ablation experiment preview / 消融实验预览
   3.4 Experiment report directory / 实验报告目录
   3.5 Method registry / 方法检索

4. Audit Log / 审计日志
   4.1 Online operation logs
   4.2 Offline operation logs
   4.3 Authentication logs
   4.4 Experiment logs
   4.5 Safety / HITL decision logs

5. Exit
```

---

## 8. 版本推进计划

### v2.0: Online incident lifecycle

已收敛到：

```text
login/session
new incident input
run integrated walkthrough
review HITL result
approve / reject / save pending
save minimal incident record
show latest incident context
write audit log
```

### v2.1: Directory and browser expansion

后续可扩展：

```text
Incident directory
Offline data directory
Experiment report directory
Audit log directory
```

### v2.2: Configuration and method registry

后续可扩展：

```text
Source site registry
Crawl schedule config preview
Scenario-derived case candidate
Method registry
```

---

## 9. 当前叙事总结

Admin Control Panel v2.0 不是生产平台，而是研究原型的系统化包装层。

它的价值是把已经完成的 integrated walkthrough 包装成：

```text
可登录
可输入事件
可运行分析
可人工审批
可保存运行时事件记录
可查看上下文
可审计追踪
```

这使项目展示从单次脚本演示升级为最小在线事件生命周期原型，同时继续保持研究 demo 的安全边界。
