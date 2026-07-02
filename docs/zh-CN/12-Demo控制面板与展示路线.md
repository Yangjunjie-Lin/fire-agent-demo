# Demo 控制面板与展示路线

## 定位

Prototype Demo Control Panel v1 用于把当前 research prototype 的模块级 demo 组织成可汇报、可自检的展示路线。

推荐顶层 showcase 是：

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

通常不直接把 implementation path 当作推荐运行入口。推荐运行入口是 `scripts/showcase_prototype.py`。

## 控制面板做什么

它用于：

- 统一展示当前 research prototype。
- 输出 Full Prototype Walkthrough。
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

`0. Full Prototype Walkthrough` 是推荐汇报入口。它输出 prototype positioning、covered capabilities、recommended demo path、safety boundary 和 research demo only 说明。

## 推荐汇报路线

```text
Static Knowledge Refresh dry-run
-> Dynamic State / Threshold Event
-> Risk / Confidence Assessment
-> Agent Brain / Evidence Bundle
-> Safety Checker / HITL
-> Optional LLM Briefing + Output Safety
-> Scenario Matrix / Ablation
```

这条路线按方法论组织，而不是按文件编号组织。

## 分类运行示例

运行 Full Prototype Walkthrough：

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

如果没有 `--allow-llm`，requires_llm=True 的 demo 会被 skipped。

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

如果某个 demo 标记为 `requires_llm=True`，但用户没有提供 `--allow-llm`，控制面板会跳过该 demo。

如果某个 demo 标记为 `writes_processed_assets=True`，但用户没有提供 `--allow-persist`，控制面板会阻止运行。

所有输出都必须明确：

```text
research_demo_only = true
real_world_execution_allowed = false
```

## 与旧 demo 的关系

功能性 demo 仍保留在 `scripts/demo/`，作为：

- module-level demo
- debugging demo
- regression demo
- 单模块开发验证入口

root-level old demo files 是 deprecated compatibility wrappers，只为旧命令兼容保留，不作为推荐入口。

关系可以概括为：

```text
scripts/showcase_prototype.py = recommended top-level showcase
scripts/demo/39_demo_prototype_control_panel.py = control panel implementation
scripts/demo/ = module-level demos
root-level old demo files = deprecated compatibility wrappers
```

控制面板不复制旧 demo 逻辑，而是通过 registry 管理已有 demo。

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
