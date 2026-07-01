# Demo 控制面板与展示路线

## 一、为什么需要 Demo 控制面板

当前项目已经进入 methodology consolidation / research prototype 收敛阶段。项目已经完成多个阶段性模块，包括 Static Knowledge Refresh、Dynamic REG、Risk / Confidence Assessment、Safety Checker / HITL、Constrained LLM briefing、Scenario Matrix + Ablation Evaluation、GraphRAG-ready Evidence Traceability & Evidence Fusion，以及 Crypto Auth / Audit Layer / Key Management supporting infrastructure。

目前的问题不是缺少 demo，而是 demo 数量较多、入口分散，不利于阶段性汇报、快速自检和新成员理解项目整体逻辑。

因此，本阶段新增 **Prototype Demo Control Panel v1**，用于把已有 demo 按模块分类整理，并提供一条推荐的 Full Prototype Walkthrough 汇报路线。

## 二、控制面板定位

该控制面板只是 **demo launcher / showcase panel**。

它用于：

* 统一展示当前 research prototype。
* 按模块分类调用已有 demo。
* 提供 compact summary。
* 方便组会汇报。
* 方便开发自检。
* 帮助说明系统当前已经完成哪些能力。

它不用于：

* 新增决策逻辑。
* 修改 processed assets。
* 自动 ingestion。
* 自动调用 LLM。
* 真实执行授权。
* 真实部署。
* 替代核心 pipeline。
* 替代 Safety Checker 或 HITL。

控制面板本身不是系统核心算法，只是 research prototype 的安全展示入口。

## 三、菜单结构

命令行交互式菜单结构如下：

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

其中 **0. Full Prototype Walkthrough** 是推荐汇报入口。它不会默认运行所有 demo，而是输出当前 research prototype 的 compact summary 和推荐展示路线。

## 四、推荐汇报路线

推荐运行：

```powershell
python scripts/demo/39_demo_prototype_control_panel.py --run full
```

该命令会输出：

* prototype positioning。
* covered capabilities。
* recommended demo path。
* safety boundary。
* research demo only 说明。

推荐讲解路线：

```text
Static Knowledge Refresh dry-run
→ Dynamic State / Threshold Event
→ Risk / Confidence Assessment
→ Agent Brain / Evidence Bundle
→ Safety Checker / HITL
→ Optional LLM Briefing + Output Safety
→ Scenario Matrix / Ablation
```

这条路线适合组会汇报，因为它不是按代码文件顺序讲，而是按 research prototype 的方法论顺序讲。

## 五、分类运行示例

列出所有 demo：

```powershell
python scripts/demo/39_demo_prototype_control_panel.py --list
```

运行 Full Prototype Walkthrough：

```powershell
python scripts/demo/39_demo_prototype_control_panel.py --run full
```

运行某个具体 demo：

```powershell
python scripts/demo/39_demo_prototype_control_panel.py --run 3.3
```

列出某一类 demo：

```powershell
python scripts/demo/39_demo_prototype_control_panel.py --category 5
```

运行 LLM 类 demo 时必须显式允许：

```powershell
python scripts/demo/39_demo_prototype_control_panel.py --run 4.3 --allow-llm
```

如果没有 `--allow-llm`，requires_llm=True 的 demo 会被 skipped。

## 六、安全边界

控制面板必须 safe-by-default。

默认行为：

* 默认不调用 LLM。
* 默认不持久化。
* 默认不自动入库。
* 默认 Static Refresh 使用 `--no-persist` / `--no-llm`。
* 默认不修改 4A / 4B / 4C processed assets。
* 默认不授权真实执行。
* 默认不启动 UI server。
* 默认不接 Neo4j。
* 默认不接 vector database。
* 默认不接真实 sensor。

如果某个 demo 标记为 `requires_llm=True`，但用户没有提供 `--allow-llm`，控制面板会返回 skipped，并说明原因。

如果某个 demo 标记为 `writes_processed_assets=True`，但用户没有提供 `--allow-persist`，控制面板会阻止运行。

即使提供 `--yes`，也不能绕过 `--allow-llm` 或 `--allow-persist` 安全边界。

所有输出都必须明确：

```text
research_demo_only = true
real_world_execution_allowed = false
```

## 七、与旧 demo 的关系

旧 demo 不删除、不重写。

旧 demo 继续作为：

* module-level demo。
* debugging demo。
* regression demo。
* 单模块开发验证入口。

控制面板只是 showcase entrypoint。它通过 registry 管理已有 demo，而不是复制旧 demo 的逻辑。

因此，控制面板和旧 demo 的关系是：

```text
旧 demo = 模块级验证入口
控制面板 = 阶段性汇报入口 / showcase launcher
```

控制面板不替代旧 demo，也不成为核心业务逻辑。

## 八、当前 registry 设计

控制面板使用 DemoEntry registry 管理 demo。

每个 entry 至少包含：

* demo_id。
* category。
* title。
* description。
* command。
* default_args。
* safe_by_default。
* writes_processed_assets。
* requires_llm。
* enabled。
* disabled_reason。

Static Refresh 相关 entry 默认包含：

```text
--no-persist
--no-llm
```

LLM 相关 entry 默认标记：

```text
requires_llm = true
```

暂时没有稳定路径的 demo 可以登记为 disabled placeholder，并说明 disabled_reason。这样可以避免控制面板猜测路径或运行不存在的脚本。

## 九、后续扩展

以后做模型准确性、更新精度、证据质量和量化评估时，可以把新指标 summary 接入控制面板，例如：

* scenario parsing accuracy。
* rule matching precision / recall。
* evidence retrieval precision@k。
* citation coverage。
* missing evidence rate。
* graph trace correctness。
* risk gate accuracy。
* HITL trigger accuracy。
* unsafe suggestion rate reduction。
* Static Refresh false positive / false negative update rate。

但需要注意：

> 控制面板不能变成核心业务逻辑。

它只能作为展示入口、汇报入口和开发自检入口。新的研究能力应该先在独立模块中实现和测试，再把 summary 接入控制面板。
