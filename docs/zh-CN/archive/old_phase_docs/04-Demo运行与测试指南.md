# Demo 运行与测试指南

当前推荐 demo route 是 Admin Full System Walkthrough。它用于阶段性汇报、retrospective 和 supervisor review，能在一个 bounded summary 中展示 Phase 1-6 safe integration loop。

## 推荐 Demo Route

查看版本和 capability summary：

```powershell
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

运行非交互 full-system walkthrough：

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

该命令不会写 `data/processed/`，不会自动 ingestion，不会启动 crawler/scheduler，不会运行 benchmark/ablation，不会调用真实传感器或真实调度系统。

## 交互式 Admin Facade

```powershell
python scripts/admin/01_admin_control_panel_v2.py
```

交互式菜单用于探索：

- new incident input
- integrated walkthrough
- admin HITL review state
- context browser
- read-only Data Browser
- offline knowledge dry-run
- evaluation preview
- capability map
- full-system walkthrough
- runtime audit / incident logs

## 旧 Demo Scripts 的角色

旧脚本仍保留用于 module-level demonstration、regression checks 或单模块调试：

```powershell
python scripts/showcase_prototype.py --run integrated
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
python scripts/demo/32_demo_risk_assessment.py
python scripts/demo/38_demo_graphrag_evidence_trace.py
```

它们不是当前文档叙事的主路线。当前 integrated presentation route 应优先使用 admin full-system walkthrough。

## 三层脚本结构

当前脚本按三层整理：

1. `scripts/smoke/`: 单个 safe capability / adapter 的 bounded smoke。
2. `scripts/integration/`: online/offline/evaluation cross-module link 检查。
3. `scripts/full_system/`: safe full-system walkthrough wrapper。

推荐快速检查：

```powershell
python scripts/smoke/01_smoke_capability_map.py
python scripts/smoke/03_smoke_data_browser_readonly.py
python scripts/smoke/04_smoke_offline_knowledge_dryrun.py
python scripts/smoke/05_smoke_evaluation_preview.py
python scripts/full_system/01_full_system_walkthrough.py --no-runtime-write
```

## 测试命令

建议每次文档/脚本整理后运行：

```powershell
python -m compileall src scripts tests
python -m unittest tests/test_admin_control_panel_v2.py -v
python -m unittest tests/test_script_entrypoints.py -v
python -m unittest tests/test_script_consolidation.py -v
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

推荐 smoke test：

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

更广泛的回归测试：

```powershell
python -m unittest discover -s tests -v
```

## 预期输出边界

Full System Walkthrough 输出的是 bounded research-demo summary。它不 dump：

- full scenario text
- structured incident full payload
- evidence chunks
- rule bodies
- action text
- final response text
- full file lists
- schema previews
- raw warnings

输出中应持续出现以下安全字段：

```text
research_demo_only=True
real_world_execution_allowed=False
allow_llm=False
allow_persist=False
automatic_ingestion_performed=False
processed_assets_modified=False
```
