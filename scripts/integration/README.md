# Integration Scripts

These scripts validate module contracts (Layer 1) and cross-module wiring (Layer 2).

```powershell
python scripts/integration/01_run_layer1_module_validation.py
python scripts/integration/02_run_layer2_cross_module_integration.py
```

Full end-to-end execution uses the scenario runner:

```powershell
python scripts/run_scenario.py --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
```
