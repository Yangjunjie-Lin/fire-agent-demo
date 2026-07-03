# Demo 控制面板与展示路线

## 定位

Prototype Demo Control Panel v1 用于把当前 research prototype 的模块级 demo 组织成可汇报、可自检的展示路线。

当前阶段已经完成：

```text
Prototype Demo v1 / Phase 1-6 Safe Integration Complete
```

因此，当前推荐的阶段性集成展示入口是 Admin Full System Walkthrough：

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

它输出 bounded full-system summary，连接 online incident flow、HITL/admin workflow state、connected/read-only Data Browser、offline knowledge dry-run、evaluation preview 和 `evaluation_ablation` versioned reporting component。它不代表生产系统完成，也不授权真实世界应急执行。

推荐可执行 integrated walkthrough 是：

```powershell
python scripts/showcase_prototype.py --run integrated
```

推荐方法论 showcase summary 是：

```powershell
python scripts/showcase_prototype.py --run full
```

列出可用 demo：

```powershell
python scripts/showcase_prototype.py --list
```

Control panel implementation 是：

```text
scripts/demo/39_demo_prototype_control_panel.py
```

Integrated walkthrough implementation 是：

```text
scripts/demo/40_demo_integrated_prototype_walkthrough.py
```

通常不直接把 implementation path 当作推荐运行入口。推荐运行入口是 `scripts/showcase_prototype.py`。

## Integrated walkthrough

Integrated walkthrough 是推荐的 executable end-to-end trace：

```powershell
python scripts/showcase_prototype.py --run integrated
python scripts/showcase_prototype.py --run 0.1
```

它会在一个共享 context 中连接现有模块：

```text
Scenario input
-> Structured incident
-> Rule matching
-> Evidence retrieval
-> Dynamic state query
-> Risk / confidence assessment
-> Agent Brain
-> Evidence bundle / citation audit
-> Safety Checker
-> HITL gate
-> Deterministic final response
-> Optional constrained LLM briefing
-> Output Safety Checker
-> Final display / fallback
-> Integrated run summary
```

`--run full` 仍然是 compact methodology route summary；`--run integrated` 才是真正执行连接后的模块 trace。

## 控制面板做什么

它用于：

- 统一展示当前 research prototype。
- 输出 Full Prototype Walkthrough summary。
- 调用 Integrated Prototype Walkthrough。
- 按模块分类调用已有 demo。
- 提供 compact summary。
- 支持组会汇报和开发自检。
- 说明系统当前已经完成哪些能力。

它不用于：

- 新增决策逻辑。
- 修改 processed assets。
- 自动 ingestion。
- 默认调用 LLM。
- 授权真实执行。
- 替代核心 pipeline。
- 替代 Safety Checker / HITL。

## 菜单结构

```text
0. Full Prototype Walkthrough / 推荐汇报路线
1. Offline Knowledge Foundation / 离线知识底座
2. Static Knowledge Refresh / 静态知识刷新
3. Online Rule-Evidence-State Fusion / 在线规则-证据-状态融合
4. Safety + HITL + LLM Boundary / 安全边界与 LLM
5. Evaluation + Ablation / 评估与消融
6. List available demos / 列出所有 demo
7. Exit
```

`0. Full Prototype Walkthrough` 是推荐汇报路线摘要。它输出 prototype positioning、covered capabilities、recommended demo path、safety boundary 和 research demo only 说明。

真正执行 integrated trace 的入口是 demo id `0.1` 或 alias `integrated`。

## 推荐汇报路线

```text
Integrated walkthrough
-> Static Knowledge Refresh dry-run
-> Dynamic State / Threshold Event
-> Risk / Confidence Assessment
-> Agent Brain / Evidence Bundle
-> Safety Checker / HITL
-> Optional LLM Briefing + Output Safety
-> Scenario Matrix / Ablation
```

这条路线按方法论组织，而不是按文件编号组织。

## 分类运行示例

运行 integrated walkthrough：

```powershell
python scripts/showcase_prototype.py --run integrated
```

运行 Full Prototype Walkthrough summary：

```powershell
python scripts/showcase_prototype.py --run full
```

运行某个具体 demo：

```powershell
python scripts/showcase_prototype.py --run 3.3
```

列出某一类 demo：

```powershell
python scripts/showcase_prototype.py --category 5
```

运行 LLM 类 demo 时必须显式允许：

```powershell
python scripts/showcase_prototype.py --run 4.3 --allow-llm
```

如果没有 `--allow-llm`，requires_llm=True 的 demo 会被 skipped。Integrated walkthrough 里的 LLM briefing 默认也会 skipped。

## Safe-by-default 边界

控制面板必须 safe-by-default：

- 默认不调用 LLM。
- 默认不持久化。
- 默认不自动入库。
- 默认 Static Refresh 使用 `--no-persist` / `--no-llm`。
- 默认不修改 4A / 4B / 4C processed assets。
- 默认不授权真实执行。
- 默认不启动 UI server。
- 默认不接 Neo4j。
- 默认不接 vector database。
- 默认不接真实 sensor。
- Admin Full System Walkthrough 只输出 bounded research-demo summary，不 dump evidence chunks、rule bodies、final response text、file contents、schema previews 或 raw warnings。
- 下一阶段是 Full Capability Invocation / Capability Invocation Matrix，而不是直接开启所有真实功能。

Integrated walkthrough 也保持：

```text
research_demo_only = true
real_world_execution_allowed = false
```

如果某个 demo 标记为 `requires_llm=True`，但用户没有提供 `--allow-llm`，控制面板会跳过该 demo。

如果某个 demo 标记为 `writes_processed_assets=True`，但用户没有提供 `--allow-persist`，控制面板会阻止运行。

## 与旧 demo 的关系

功能性 demo 仍保留在 `scripts/demo/`，作为：

- module-level demo
- debugging demo
- regression demo
- 单模块开发验证入口

root-level old demo files 是 deprecated compatibility wrappers，只为旧命令兼容保留，不作为推荐入口。

关系可以概括为：

```text
scripts/showcase_prototype.py = historical showcase entrypoint
scripts/demo/39_demo_prototype_control_panel.py = control panel implementation
scripts/demo/40_demo_integrated_prototype_walkthrough.py = integrated executable trace
scripts/demo/ = module-level demos
root-level old demo files = deprecated compatibility wrappers
```

控制面板不复制旧 demo 逻辑，而是通过 registry 管理已有 demo。Integrated walkthrough 也只负责 module wiring / orchestration，不新增核心算法。

## 后续扩展

后续如果接入更多 evaluation summary，可以加入：

- rule precision / recall
- evidence precision@k
- citation coverage
- missing evidence rate
- graph trace correctness
- risk gate accuracy
- HITL trigger accuracy
- unsafe suggestion rate
- Static Refresh false positive / false negative update rate

控制面板仍应只作为展示入口和开发自检入口，不应变成核心业务逻辑。
