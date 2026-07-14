# Running and Testing

Canonical run / test guide. Chinese: [`../zh-CN/04-运行与测试.md`](../zh-CN/04-运行与测试.md). Scripts: [`../../scripts/README.md`](../../scripts/README.md).

This project does not train or fine-tune foundation language models. `real_world_execution_allowed=false`.

## Scenario

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --resource-config configs/resources/default_v1.yaml \
  --runtime-config configs/runtime/default_v1.yaml \
  --full
```

Optional `--resource-config` / `--runtime-config` pin Resource Bundle and Runtime Config (defaults: `configs/resources/default_v1.yaml`, `configs/runtime/default_v1.yaml`).

- `default_v1`: development unreviewed bundle; `formal_reviewed_v1`: approved-only (may fail until resources are reviewed).
- Large-scale runs: warmup **copies** cases (does not shrink the formal set); `execution_id` distinguishes repetitions; ablation uses effective resource SHA.

Large-scale batch, sharding, resume, and resource comparison: [`07-resource-configuration-and-large-scale-experiments.md`](07-resource-configuration-and-large-scale-experiments.md).

## Modules

```powershell
python scripts/modules/01_run_offline_knowledge_foundation.py
python scripts/modules/02_run_static_knowledge_refresh.py
python scripts/modules/03_run_safe_router.py
python scripts/modules/04_run_kg_graphrag_evidence.py
python scripts/modules/05_run_dynamic_state.py
python scripts/modules/06_run_rule_evidence_state_fusion.py
python scripts/modules/07_run_safety_hitl_llm_boundary.py
python scripts/modules/08_run_llm_briefing.py
```

## Integration

```text
Layer 1 = module validation
Layer 2 = cross-module integration
Full    = run_scenario.py
```

```powershell
python scripts/integration/01_run_layer1_module_validation.py
python scripts/integration/02_run_layer2_cross_module_integration.py
```

## Evaluate (short)

```bash
python scripts/run_scenario.py --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl --evaluate ...
python scripts/evaluation/fireagent_bench/compare_methods.py --cases ... --llm-mode mock
```

See [`05-evaluation-and-reproducibility.md`](05-evaluation-and-reproducibility.md).

## Tests

```powershell
python -m compileall src scripts tests
python -m unittest discover tests/modules -v
python -m unittest discover tests/integration -v
python -m unittest discover tests/evaluation -v
```
